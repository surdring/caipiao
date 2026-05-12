import express from "express";
import { createServer as createViteServer } from "vite";
import path from "path";
import { createProxyMiddleware } from "http-proxy-middleware";
import { initDb, dbInit } from "./db";

async function startServer() {
  const app = express();
  const PORT = 3000;

  // Initialize Data (SQLite for predictions)
  initDb();

  // API Routes — Local SQLite (归档功能，不代理)
  app.get("/api/health", (req, res) => {
    res.json({ status: "ok" });
  });

  // Proxy to Python FastAPI backend（必须在 body parser 之前注册，否则 POST body stream 会被消费）
  // Python 后端未启动时，中间件将返回 502 Bad Gateway（非静默失败）
  const pythonBackendUrl = process.env.PYTHON_API_URL || "http://localhost:5000";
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

  // 本地路由的 body parser（在 proxy 之后，避免消费代理路由的 body stream）
  app.use("/api/predictions", express.json());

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
    dbInit.all(`SELECT * FROM predictions ORDER BY saved_at DESC`, (err, rows) => {
      if (err) return res.status(500).json({ error: err.message });
      const formatted = rows.map((r: any) => ({
        id: r.id,
        date: r.date,
        lotteryType: r.lottery_type,
        qimen: JSON.parse(r.qimen_data),
        strategies: JSON.parse(r.strategies),
        stats: JSON.parse(r.stats),
        savedAt: r.saved_at,
      }));
      res.json(formatted);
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
