import express from "express";
import { createServer as createViteServer } from "vite";
import path from "path";
import { createProxyMiddleware } from "http-proxy-middleware";
import { initDb, dbInit } from "./db";
import dotenv from "dotenv";

dotenv.config();

function loadProviderPresets(): Array<{
  id: string;
  name: string;
  baseUrl: string;
  needsApiKey: boolean;
  defaultApiKey?: string;
}> {
  const presets: Array<{
    id: string;
    name: string;
    baseUrl: string;
    needsApiKey: boolean;
    defaultApiKey?: string;
  }> = [];

  const prefix = "PROVIDER_";
  const providerIds = new Set<string>();

  for (const [key, value] of Object.entries(process.env)) {
    if (key.startsWith(prefix) && key.endsWith("_NAME") && value) {
      const id = key.slice(prefix.length, -5).toLowerCase();
      if (id && id !== 'custom') {
        providerIds.add(id);
      }
    }
  }

  const customId = process.env.PROVIDER_CUSTOM_NAME ? 'custom' : null;

  for (const id of [...providerIds, ...(customId ? [customId] : [])]) {
    const upperId = id.toUpperCase();
    const name = process.env[`PROVIDER_${upperId}_NAME`] || id;
    const baseUrl = process.env[`PROVIDER_${upperId}_BASE_URL`] || "";
    const apiKey = process.env[`PROVIDER_${upperId}_API_KEY`] || "";

    if (!name) continue;

    presets.push({
      id,
      name,
      baseUrl,
      needsApiKey: !baseUrl.includes('localhost') && !baseUrl.includes('127.0.0.1'),
      defaultApiKey: apiKey || undefined,
    });
  }

  return presets.sort((a, b) => {
    if (a.id === 'custom') return 1;
    if (b.id === 'custom') return -1;
    return a.name.localeCompare(b.name, 'zh');
  });
}

async function startServer() {
  const app = express();
  const PORT = 5174;

  // Initialize Data (SQLite for predictions)
  initDb();

  // API Routes — Local SQLite (归档功能，不代理)
  app.get("/api/health", (req, res) => {
    res.json({ status: "ok" });
  });

  // Proxy to Python FastAPI backend（必须在 body parser 之前注册，否则 POST body stream 会被消费）
  // Python 后端未启动时，中间件将返回 502 Bad Gateway（非静默失败）
  const pythonBackendUrl = process.env.PYTHON_API_URL || "http://localhost:5001";
  const pythonProxy = createProxyMiddleware({
    target: pythonBackendUrl,
    changeOrigin: true,
    logLevel: "warn",
    onError: (err: Error, _req: express.Request, res: express.Response) => {
      res.status(502).json({
        error: "后端服务未启动",
        detail: "请确保 Python FastAPI 服务运行在 " + pythonBackendUrl,
      });
    },
  });

  app.use("/api/qimen", pythonProxy);
  app.use("/api/statistics", pythonProxy);
  app.use("/api/history", pythonProxy);
  app.use("/api/review", pythonProxy);

  // 本地路由的 body parser（在 proxy 之后，避免消费代理路由的 body stream）
  app.use("/api/predictions", express.json());
  app.use("/api/review", express.json());
  app.use("/api/ai", express.json());

  app.post("/api/predictions/save", (req, res) => {
    const { date, lotteryType, data } = req.body;
    const qimenData = JSON.stringify(data.qimen);
    const strategies = JSON.stringify(data.strategies);
    const stats = JSON.stringify(data.stats);

    dbInit.run(
      `INSERT INTO predictions (date, lottery_type, qimen_data, strategies, stats) VALUES (?, ?, ?, ?, ?)`,
      [date, lotteryType, qimenData, strategies, stats],
      function (err) {
        if (err) return res.status(500).json({ error: err.message });
        res.json({ id: this.lastID, message: "Saved successfully" });
      }
    );
  });

  app.get("/api/predictions", (req, res) => {
    const manualSql = `SELECT id, date, lottery_type, qimen_data, strategies, stats, saved_at FROM predictions ORDER BY saved_at DESC`;
    const autoSql = `SELECT id, draw_date as date, lottery_type, qimen_data, strategies, stats, created_at as saved_at FROM auto_predictions ORDER BY created_at DESC`;

    dbInit.all(manualSql, (err, manualRows: any[]) => {
      if (err) return res.status(500).json({ error: err.message });

      dbInit.all(autoSql, (err2, autoRows: any[]) => {
        if (err2) return res.status(500).json({ error: err2.message });

        const formatRow = (r: any) => ({
          id: r.id,
          date: r.date,
          lotteryType: r.lottery_type,
          qimen: r.qimen_data ? JSON.parse(r.qimen_data) : null,
          strategies: r.strategies ? JSON.parse(r.strategies) : [],
          stats: r.stats ? JSON.parse(r.stats) : null,
          savedAt: r.saved_at,
        });

        const all = [...manualRows.map(formatRow), ...autoRows.map(formatRow)];
        all.sort((a, b) => (b.savedAt || '').localeCompare(a.savedAt || ''));
        res.json(all);
      });
    });
  });

  app.post("/api/predictions/feedback", (req, res) => {
    const { predictionId, strategyGroup, isHelpful } = req.body;
    dbInit.run(
      `INSERT INTO feedback (prediction_id, strategy_group, is_helpful) VALUES (?, ?, ?)`,
      [predictionId, strategyGroup, isHelpful],
      function (err) {
        if (err) return res.status(500).json({ error: err.message });
        res.json({ success: true, id: this.lastID });
      }
    );
  });

  app.get("/api/predictions/with-results", (req, res) => {
    const lotteryType = req.query.lotteryType as string | undefined;

    const autoSql = `
      SELECT ap.id, ap.draw_date, ap.lottery_type, ap.draw_no,
             ap.dun_type, ap.ju_number, ap.dun_ju, ap.yuan,
             ap.solar_term, ap.day_gan, ap.day_zhi, ap.xun_shou,
             ap.qimen_data, ap.strategies, ap.stats, ap.status, ap.created_at,
             lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
             lr.blue, lr.blue_1, lr.blue_2,
             rv.id as review_id, rv.review_type, rv.strategy_hits,
             rv.best_strategy_group, rv.best_strategy_name,
             rv.best_hit_count, rv.total_red_hits, rv.total_blue_hits,
             rv.review_summary, rv.created_at as review_created_at
      FROM auto_predictions ap
      LEFT JOIN lottery_results lr ON ap.draw_date = lr.draw_date AND ap.lottery_type = lr.lottery_type
      LEFT JOIN reviews rv ON rv.prediction_id = ap.id
    `;

    const manualSql = `
      SELECT p.id, p.date as draw_date, p.lottery_type, NULL as draw_no,
             NULL as dun_type, NULL as ju_number, NULL as dun_ju, NULL as yuan,
             NULL as solar_term, NULL as day_gan, NULL as day_zhi, NULL as xun_shou,
             p.qimen_data, p.strategies, p.stats, 'manual' as status, p.saved_at as created_at,
             lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
             lr.blue, lr.blue_1, lr.blue_2,
             NULL as review_id, NULL as review_type, NULL as strategy_hits,
             NULL as best_strategy_group, NULL as best_strategy_name,
             NULL as best_hit_count, NULL as total_red_hits, NULL as total_blue_hits,
             NULL as review_summary, NULL as review_created_at
      FROM predictions p
      LEFT JOIN lottery_results lr ON p.date = lr.draw_date AND p.lottery_type = lr.lottery_type
    `;

    const params: any[] = [];
    let autoFiltered = autoSql;
    let manualFiltered = manualSql;
    if (lotteryType) {
      autoFiltered += ` WHERE ap.lottery_type = ?`;
      manualFiltered += ` WHERE p.lottery_type = ?`;
      params.push(lotteryType);
    }
    autoFiltered += ` ORDER BY ap.draw_date DESC, ap.id DESC`;
    manualFiltered += ` ORDER BY p.date DESC, p.id DESC`;

    const formatRow = (r: any) => {
      const result: any = {};
      if (r.red_1) {
        if (r.lottery_type === 'ssq') {
          result.reds = [r.red_1, r.red_2, r.red_3, r.red_4, r.red_5, r.red_6].filter(Boolean);
          result.blues = r.blue ? [r.blue] : [];
        } else {
          result.reds = [r.red_1, r.red_2, r.red_3, r.red_4, r.red_5].filter(Boolean);
          result.blues = [r.blue_1, r.blue_2].filter(Boolean);
        }
      }

      let review = undefined;
      if (r.review_id) {
        review = {
          id: r.review_id,
          reviewType: r.review_type,
          strategyHits: r.strategy_hits ? JSON.parse(r.strategy_hits) : [],
          bestStrategyGroup: r.best_strategy_group,
          bestStrategyName: r.best_strategy_name,
          bestHitCount: r.best_hit_count,
          totalRedHits: r.total_red_hits,
          totalBlueHits: r.total_blue_hits,
          reviewSummary: r.review_summary,
          createdAt: r.review_created_at,
        };
      }

      return {
        id: r.id,
        date: r.draw_date,
        lotteryType: r.lottery_type,
        drawNo: r.draw_no,
        qimen: r.qimen_data ? JSON.parse(r.qimen_data) : null,
        strategies: r.strategies ? JSON.parse(r.strategies) : [],
        stats: r.stats ? JSON.parse(r.stats) : null,
        status: r.status,
        savedAt: r.created_at,
        result: Object.keys(result).length > 0 ? result : undefined,
        review,
      };
    };

    dbInit.all(autoFiltered, params, (err, autoRows: any[]) => {
      if (err) return res.status(500).json({ error: err.message });

      dbInit.all(manualFiltered, params, (err2, manualRows: any[]) => {
        if (err2) return res.status(500).json({ error: err2.message });

        const all = [
          ...autoRows.map(formatRow),
          ...manualRows.map(formatRow),
        ];
        all.sort((a, b) => (b.savedAt || '').localeCompare(a.savedAt || ''));
        res.json(all);
      });
    });
  });

  app.get("/api/predictions/:id/result", (req, res) => {
    const id = req.params.id;

    const sql = `
      SELECT ap.id, ap.draw_date, ap.lottery_type, ap.draw_no,
             ap.qimen_data, ap.strategies, ap.stats, ap.status,
             lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6,
             lr.blue, lr.blue_1, lr.blue_2,
             rv.id as review_id, rv.review_type, rv.strategy_hits,
             rv.best_strategy_group, rv.best_strategy_name,
             rv.best_hit_count, rv.total_red_hits, rv.total_blue_hits,
             rv.review_summary, rv.created_at as review_created_at
      FROM auto_predictions ap
      LEFT JOIN lottery_results lr ON ap.draw_date = lr.draw_date AND ap.lottery_type = lr.lottery_type
      LEFT JOIN reviews rv ON rv.prediction_id = ap.id
      WHERE ap.id = ?
    `;

    dbInit.get(sql, [id], (err, r: any) => {
      if (err) return res.status(500).json({ error: err.message });
      if (!r) return res.status(404).json({ error: '记录不存在' });

      const result: any = {};
      if (r.red_1) {
        if (r.lottery_type === 'ssq') {
          result.reds = [r.red_1, r.red_2, r.red_3, r.red_4, r.red_5, r.red_6].filter(Boolean);
          result.blues = r.blue ? [r.blue] : [];
        } else {
          result.reds = [r.red_1, r.red_2, r.red_3, r.red_4, r.red_5].filter(Boolean);
          result.blues = [r.blue_1, r.blue_2].filter(Boolean);
        }
      }

      let review = undefined;
      if (r.review_id) {
        review = {
          id: r.review_id,
          reviewType: r.review_type,
          strategyHits: r.strategy_hits ? JSON.parse(r.strategy_hits) : [],
          bestStrategyGroup: r.best_strategy_group,
          bestStrategyName: r.best_strategy_name,
          bestHitCount: r.best_hit_count,
          totalRedHits: r.total_red_hits,
          totalBlueHits: r.total_blue_hits,
          reviewSummary: r.review_summary,
          createdAt: r.review_created_at,
        };
      }

      res.json({
        id: r.id,
        date: r.draw_date,
        lotteryType: r.lottery_type,
        drawNo: r.draw_no,
        qimen: r.qimen_data ? JSON.parse(r.qimen_data) : null,
        strategies: r.strategies ? JSON.parse(r.strategies) : [],
        stats: r.stats ? JSON.parse(r.stats) : null,
        status: r.status,
        result: Object.keys(result).length > 0 ? result : undefined,
        review,
      });
    });
  });

  app.post("/api/predictions/:id/review", (req, res) => {
    const id = parseInt(req.params.id);

    const sql = `SELECT id, draw_date, lottery_type, strategies, status FROM auto_predictions WHERE id = ?`;

    dbInit.get(sql, [id], (err, pred: any) => {
      if (err) return res.status(500).json({ error: err.message });
      if (!pred) return res.status(404).json({ error: '推演记录不存在' });

      const resultSql = `SELECT * FROM lottery_results WHERE draw_date = ? AND lottery_type = ?`;
      dbInit.get(resultSql, [pred.draw_date, pred.lottery_type], (err2, lr: any) => {
        if (err2) return res.status(500).json({ error: err2.message });
        if (!lr) return res.status(400).json({ error: '开奖号码尚未获取，无法复盘' });

        const strategies = pred.strategies ? JSON.parse(pred.strategies) : [];

        let actualReds: string[] = [];
        let actualBlues: string[] = [];

        if (pred.lottery_type === 'ssq') {
          actualReds = [lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5, lr.red_6].filter(Boolean);
          actualBlues = lr.blue ? [lr.blue] : [];
        } else {
          actualReds = [lr.red_1, lr.red_2, lr.red_3, lr.red_4, lr.red_5].filter(Boolean);
          actualBlues = [lr.blue_1, lr.blue_2].filter(Boolean);
        }

        const strategyHits = strategies.map((s: any) => {
          const predReds = s.red || [];
          const predBlues = s.blue || [];
          const redHits = predReds.filter((n: string) => actualReds.includes(n));
          const blueHits = predBlues.filter((n: string) => actualBlues.includes(n));
          return {
            group: s.group,
            strategyName: s.strategyName,
            predictedReds: predReds,
            predictedBlues: predBlues,
            redHits,
            blueHits,
            redHitCount: redHits.length,
            blueHitCount: blueHits.length,
            totalHitCount: redHits.length + blueHits.length,
          };
        });

        let bestGroup = null;
        let bestName = '';
        let bestHitCount = -1;
        for (const sh of strategyHits) {
          if (sh.totalHitCount > bestHitCount) {
            bestHitCount = sh.totalHitCount;
            bestGroup = sh.group;
            bestName = sh.strategyName;
          }
        }

        const s5 = strategyHits.find((sh: any) => sh.group === 5) || strategyHits[0];
        const totalRedHits = s5 ? s5.redHitCount : 0;
        const totalBlueHits = s5 ? s5.blueHitCount : 0;

        const typeName = pred.lottery_type === 'ssq' ? '双色球' : '大乐透';
        const s5RedTotal = s5 ? s5.predictedReds.length : 6;
        const s5BlueTotal = s5 ? s5.predictedBlues.length : 1;
        const reviewSummary = `${typeName} ${pred.draw_date} 期复盘：${s5 ? s5.strategyName : '综合加权策略'}命中 ${totalRedHits}/${s5RedTotal}+${totalBlueHits}/${s5BlueTotal}，最佳策略为「${bestName}」命中 ${bestHitCount} 个号码。`;

        const strategyHitsJson = JSON.stringify(strategyHits);

        dbInit.run(
          `UPDATE auto_predictions SET status = 'matched', draw_no = ? WHERE id = ?`,
          [lr.draw_no, id]
        );

        dbInit.run(
          `INSERT OR REPLACE INTO reviews
           (prediction_id, draw_date, lottery_type, draw_no, review_type, strategy_hits,
            best_strategy_group, best_strategy_name, best_hit_count, total_red_hits, total_blue_hits, review_summary)
           VALUES (?, ?, ?, ?, 'manual', ?, ?, ?, ?, ?, ?, ?)`,
          [id, pred.draw_date, pred.lottery_type, lr.draw_no, strategyHitsJson,
           bestGroup, bestName, bestHitCount, totalRedHits, totalBlueHits, reviewSummary],
          function(err3) {
            if (err3) return res.status(500).json({ error: err3.message });
            res.json({
              id: this.lastID,
              predictionId: id,
              reviewType: 'manual',
              strategyHits,
              bestStrategyGroup: bestGroup,
              bestStrategyName: bestName,
              bestHitCount,
              totalRedHits,
              totalBlueHits,
              reviewSummary,
            });
          }
        );
      });
    });
  });

  // ============================================================
  // AI 模型配置与管理 API
  // ============================================================

  app.get("/api/ai/models", (req, res) => {
    const defaultModel = process.env.AI_DEFAULT_MODEL || "gpt-4o-mini";
    const defaultBaseUrl = process.env.AI_BASE_URL || "https://api.openai.com/v1";
    const hasApiKey = !!process.env.OPENAI_API_KEY;

    const aiModelsStr = process.env.AI_MODELS || "";
    const models = aiModelsStr ? aiModelsStr.split(",").map(m => m.trim()).filter(Boolean) : [defaultModel];

    const providerPresets = loadProviderPresets();

    res.json({
      default: defaultModel,
      models,
      baseUrl: defaultBaseUrl,
      hasApiKey,
      providerPresets,
    });
  });

  app.post("/api/ai/fetch-models", async (req, res) => {
    const { apiKey, baseUrl } = req.body;

    const targetUrl = baseUrl || "https://api.openai.com/v1";
    const key = apiKey || process.env.OPENAI_API_KEY;

    if (!key) {
      return res.status(400).json({ error: "请提供 API Key" });
    }

    try {
      const response = await fetch(`${targetUrl}/models`, {
        headers: {
          Authorization: `Bearer ${key}`,
          "Content-Type": "application/json",
        },
      });

      if (!response.ok) {
        const text = await response.text();
        return res.status(response.status).json({ error: `获取模型列表失败: ${text}` });
      }

      const data = await response.json();
      const allModels = (data.data || [])
        .map((m: any) => m.id)
        .filter((id: string) => !id.includes("embed") && !id.includes("moderation") && !id.includes("dall-e") && !id.includes("whisper") && !id.includes("tts"));

      const freeModels = allModels.filter((id: string) =>
        id.includes("gpt-4o-mini") || id.includes("gpt-3.5") || id.includes("deepseek-chat")
      );

      res.json({ models: allModels, freeModels });
    } catch (e: any) {
      res.status(500).json({ error: e.message || "网络请求失败" });
    }
  });

  app.post("/api/ai/save-config", (req, res) => {
    const { providerId, apiKey, baseUrl, model, models } = req.body;

    if (apiKey) {
      process.env.OPENAI_API_KEY = apiKey;
    }
    if (baseUrl) {
      process.env.AI_BASE_URL = baseUrl;
    }
    if (model) {
      process.env.AI_DEFAULT_MODEL = model;
    }

    const savedModels = models ? models.split(',').filter(Boolean) : undefined;

    res.json({
      success: true,
      message: "配置已保存（当前会话有效）",
      apiKey: apiKey || '',
      baseUrl: baseUrl || process.env.AI_BASE_URL || '',
      model: model || process.env.AI_DEFAULT_MODEL || '',
      models: savedModels || [],
    });
  });

  app.post("/api/ai/test-model", async (req, res) => {
    const { model, apiKey, baseUrl } = req.body;

    const targetUrl = baseUrl || process.env.AI_BASE_URL || "https://api.openai.com/v1";
    const key = apiKey || process.env.OPENAI_API_KEY;
    const targetModel = model || process.env.AI_DEFAULT_MODEL || 'gpt-4o-mini';

    if (!key) {
      return res.status(400).json({
        success: false,
        error: "请先配置 API Key",
      });
    }

    try {
      const startTime = Date.now();
      const response = await fetch(`${targetUrl}/chat/completions`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${key}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model: targetModel,
          messages: [
            { role: 'user', content: '请回复"测试成功"这四个字' },
          ],
          max_tokens: 10,
        }),
      });

      if (!response.ok) {
        const text = await response.text();
        return res.json({
          success: false,
          error: `API 调用失败 (${response.status}): ${text}`,
        });
      }

      const data = await response.json();
      const latency = Date.now() - startTime;

      res.json({
        success: true,
        latency,
        reply: data.choices?.[0]?.message?.content || '',
        model: data.model || targetModel,
      });
    } catch (error: any) {
      res.json({
        success: false,
        error: error.message || '测试请求失败',
      });
    }
  });

  app.post("/api/ai/generate-report", async (req, res) => {
    const requestStartTime = Date.now();
    
    console.log('\n' + '='.repeat(60));
    console.log('🤖 [AI复盘] 收到生成报告请求');
    console.log('='.repeat(60));
    
    const { providerId, apiKey, baseUrl, model, lotteryType, dashboardData, strategyStats, trendData } = req.body;

    const targetUrl = baseUrl || process.env.AI_BASE_URL || "https://api.openai.com/v1";
    const key = apiKey || process.env.OPENAI_API_KEY;
    const targetModel = model || process.env.AI_DEFAULT_MODEL || 'gpt-4o-mini';

    const isLocalProvider = targetUrl.includes('localhost') || targetUrl.includes('127.0.0.1');

    console.log('📋 [配置信息]');
    console.log('   提供商ID:', providerId || '未指定');
    console.log('   目标URL:', targetUrl);
    console.log('   模型:', targetModel);
    if (isLocalProvider) {
      console.log('   API Key: 本地模型无需 API Key');
    } else {
      console.log('   API Key:', key ? `${key.substring(0, 8)}...${key.substring(key.length - 4)}` : '❌ 未提供');
      console.log('   Key长度:', key?.length || 0);
    }

    if (!isLocalProvider && !key) {
      console.error('❌ [AI复盘] 错误: 缺少 API Key');
      return res.status(400).json({ error: "请先配置 API Key" });
    }

    const typeName = lotteryType === 'ssq' ? '双色球' : lotteryType === 'lotto' ? '大乐透' : '全部彩种';

    console.log('📊 [数据统计]');
    console.log('   彩种:', typeName);
    console.log('   总推演期数:', dashboardData?.totalPredictions || 0);
    console.log('   已开奖期数:', dashboardData?.matchedCount || 0);
    console.log('   红球平均命中:', dashboardData?.avgRedHits || 0);
    console.log('   蓝球平均命中:', dashboardData?.avgBlueHits || 0);
    console.log('   策略数量:', strategyStats?.length || 0);
    console.log('   趋势数据点:', trendData?.length || 0);

    const prompt = `你是一位专业的数据分析系统，直接输出分析报告正文。

【严格输出要求】
- ❌ 禁止输出任何问候语、确认语（如"好的"、"请查收"）
- ❌ 禁止自我介绍或开场白
- ❌ 禁止重复标题（不要写"AI复盘分析报告"等总标题）
- ✅ 直接从第一级板块开始（如"## 1. 总体表现"）
- ✅ 使用 Markdown 格式（表格用 | 分隔，标题用 ## 或 ###）

【数据概况】
- 彩种：${typeName}
- 推演期数：${dashboardData?.totalPredictions || 0}期
- 已开奖：${dashboardData?.matchedCount || 0}期
- 红球均命中：${dashboardData?.avgRedHits || 0}
- 蓝球均命中：${dashboardData?.avgBlueHits || 0}

【策略统计数据】
${JSON.stringify(strategyStats, null, 2)}

【近期趋势（最近10期）】
${JSON.stringify(trendData?.slice(-10), null, 2)}

【报告结构要求】

## 1. 总体表现
概述推演覆盖情况、平均命中率、与随机分布的对比

## 2. 策略排名与分析
使用Markdown表格展示各策略表现：
| 排名 | 策略名称 | 平均红球命中 | 平均蓝球命中 | 综合评价 |
|------|---------|-------------|-------------|---------|
| 1    | xxx     | x.xx        | x.xx        | 优/良/中/差 |

按平均命中数降序排列，分析优劣原因

## 3. 趋势发现
分析近期命中率变化、异常波动点

## 4. 维度交叉分析（如有数据）
不同局数/节气条件下的表现差异

## 5. 改进建议
基于数据的策略优化方向

## 6. 免责声明
必须包含：「彩票为独立随机事件，历史统计异常不等于未来预测有效。本复盘报告仅供研究参考，不构成任何投注建议。」

【格式要求】
- 使用标准 Markdown 语法
- 表格必须完整（表头+分隔线+数据行）
- 数据引用精确到小数点后2位
- 语言简洁专业，避免废话`;

    console.log('📝 [Prompt 长度]:', prompt.length, '字符');

    try {
      console.log(`🚀 [AI复盘] 调用 LLM API...`);
      console.log(`   目标: ${targetUrl}/chat/completions`);
      
      const apiStartTime = Date.now();

      const headers: Record<string, string> = {
        "Content-Type": "application/json",
      };
      if (!isLocalProvider && key) {
        headers["Authorization"] = `Bearer ${key}`;
      }

      const response = await fetch(`${targetUrl}/chat/completions`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          model: targetModel,
          messages: [
            { role: "system", content: "你是一位精通统计学和奇门遁甲的数据分析师，擅长从数据中发现规律并给出专业建议。" },
            { role: "user", content: prompt },
          ],
          temperature: 0.7,
          max_tokens: 65536,  // 增加到8000，确保完整输出长报告
        }),
      });

      const apiLatency = Date.now() - apiStartTime;
      console.log(`⏱️  [API 响应时间]: ${apiLatency}ms`);
      console.log(`📡  [HTTP 状态码]: ${response.status}`);

      if (!response.ok) {
        const text = await response.text();
        console.error(`❌ [AI复盘] API 调用失败 (${response.status}):`);
        console.error('   响应内容:', text.substring(0, 500));
        
        const totalLatency = Date.now() - requestStartTime;
        console.log(`⏱️  [总耗时]: ${totalLatency}ms`);
        console.log('='.repeat(60) + '\n');
        
        return res.status(response.status).json({ error: `AI 请求失败: ${text}` });
      }

      const data = await response.json();
      
      console.log('🔍 [API 原始响应数据结构]:');
      console.log('   完整数据:', JSON.stringify(data, null, 2).substring(0, 3000));
      console.log('   data.keys:', Object.keys(data));
      console.log('   data.choices:', Array.isArray(data.choices) ? `数组长度=${data.choices.length}` : typeof data.choices);
      
      // 检查是否被截断（finish_reason）
      if (data.choices?.[0]?.finish_reason) {
        console.log('⚠️  [生成完成原因]:', data.choices[0].finish_reason);
        if (data.choices[0].finish_reason === 'length') {
          console.error('❌ [严重警告] 报告因达到 max_tokens 上限而被截断！');
          console.error('   建议：增大 max_tokens 参数或简化 Prompt');
        }
      }
      
      if (Array.isArray(data.choices) && data.choices.length > 0) {
        const firstChoice = data.choices[0];
        console.log('   choices[0].keys:', Object.keys(firstChoice));
        console.log('   choices[0].message:', JSON.stringify(firstChoice.message));
        console.log('   choices[0].message?.content 长度:', firstChoice?.message?.content?.length || 0);
        console.log('   choices[0].text (备选):', firstChoice?.text || '不存在');
      } else {
        console.error('⚠️  [警告] data.choices 为空或格式异常！');
        if (data.output) {
          console.log('   尝试 data.output:', JSON.stringify(data.output).substring(0, 500));
        }
        if (data.result) {
          console.log('   尝试 data.result:', JSON.stringify(data.result).substring(0, 500));
        }
        if (data.response) {
          console.log('   尝试 data.response:', JSON.stringify(data.response).substring(0, 500));
        }
        if (data.text) {
          console.log('   尝试 data.text:', data.text.substring(0, 500));
        }
        if (data.content) {
          console.log('   尝试 data.content:', data.content.substring(0, 500));
        }
      }

      let report = "";
      
      // 标准OpenAI格式
      if (data.choices?.[0]?.message?.content) {
        report = data.choices[0].message.content;
        console.log('✅ 使用标准 OpenAI 格式解析');
      } 
      // 备选：有些API返回 text 字段
      else if (data.choices?.[0]?.text) {
        report = data.choices[0].text;
        console.log('✅ 使用 choices[0].text 格式解析');
      } 
      // 备选：直接在顶层
      else if (typeof data.text === 'string' && data.text.length > 10) {
        report = data.text;
        console.log('✅ 使用 data.text 格式解析');
      } 
      // 备选：content字段
      else if (typeof data.content === 'string' && data.content.length > 10) {
        report = data.content;
        console.log('✅ 使用 data.content 格式解析');
      } 
      // 备选：output字段
      else if (data.output && typeof data.output === 'string') {
        report = data.output;
        console.log('✅ 使用 data.output 格式解析');
      } 
      // 备选：result字段
      else if (data.result && typeof data.result === 'string') {
        report = data.result;
        console.log('✅ 使用 data.result 格式解析');
      } 
      // 兜底
      else {
        report = "AI 未返回有效报告";
        console.error('❌ 无法从任何已知格式中提取报告内容');
      }

      const totalLatency = Date.now() - requestStartTime;
      
      console.log('✅ [AI复盘] 报告生成成功');
      console.log(`⏱️  [总耗时]: ${totalLatency}ms (其中 API: ${apiLatency}ms)`);
      console.log('📄 [报告长度]:', report.length, '字符');
      console.log('🤖 [返回模型]:', data.model || targetModel);
      console.log('📊 [Token 使用]:', {
        prompt_tokens: data.usage?.prompt_tokens || 'N/A',
        completion_tokens: data.usage?.completion_tokens || 'N/A',
        total_tokens: data.usage?.total_tokens || 'N/A',
      });
      console.log('📝 [报告预览]:', report.substring(0, 300) + (report.length > 300 ? '\n...(省略)...' : ''));
      console.log('='.repeat(60) + '\n');

      res.json({ report });
    } catch (e: any) {
      const totalLatency = Date.now() - requestStartTime;
      
      console.error('❌ [AI复盘] 请求异常:');
      console.error('   错误类型:', e.constructor.name);
      console.error('   错误消息:', e.message);
      console.error('   错误堆栈:', e.stack?.split('\n').slice(0, 5).join('\n'));
      console.error(`⏱️  [总耗时]: ${totalLatency}ms`);
      console.log('='.repeat(60) + '\n');
      
      res.status(500).json({ error: e.message || "AI 请求失败" });
    }
  });

  // Vite middleware for development
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), 'dist');
    app.use(express.static(distPath));
    app.get('*', (req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server running on http://localhost:${PORT}`);
  });
}

startServer();
