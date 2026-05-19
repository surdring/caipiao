import { ModelsInfo, TestModelResult } from '../components/model-config/types';

const API_BASE = '';

export async function fetchModels(): Promise<ModelsInfo> {
  const res = await fetch(`${API_BASE}/api/ai/models`);
  if (!res.ok) {
    throw new Error(`获取模型配置失败 (${res.status})`);
  }
  return res.json();
}

export async function fetchModelsFromProvider(
  apiKey?: string,
  baseUrl?: string
): Promise<{ models: string[]; freeModels: string[] }> {
  const res = await fetch(`${API_BASE}/api/ai/fetch-models`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ apiKey, baseUrl }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `获取模型列表失败 (${res.status})`);
  }
  return res.json();
}

export async function saveConfig(config: {
  providerId?: string;
  apiKey: string;
  baseUrl: string;
  model: string;
  models?: string;
}): Promise<{ apiKey: string; baseUrl: string; model: string; models: string[] }> {
  const res = await fetch(`${API_BASE}/api/ai/save-config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `保存配置失败 (${res.status})`);
  }
  return res.json();
}

export async function testModel(
  model?: string,
  apiKey?: string,
  baseUrl?: string
): Promise<TestModelResult> {
  const res = await fetch(`${API_BASE}/api/ai/test-model`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, apiKey, baseUrl }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `测试模型失败 (${res.status})`);
  }
  return res.json();
}

export async function generateAIReport(params: {
  providerId: string;
  apiKey: string;
  baseUrl: string;
  model: string;
  lotteryType: string;
  dashboardData: Record<string, unknown>;
  strategyStats: Record<string, unknown>[];
  trendData: Record<string, unknown>[];
}): Promise<{ report: string }> {
  
  const startTime = Date.now();
  
  console.log('📤 [geminiService] 发送 AI 报告生成请求');
  console.log('   目标:', `${API_BASE}/api/ai/generate-report`);
  console.log('   参数:', {
    providerId: params.providerId,
    model: params.model,
    baseUrl: params.baseUrl?.replace(/\/v1$/, '/...'),
    lotteryType: params.lotteryType,
    hasApiKey: !!params.apiKey,
    dashboardDataKeys: Object.keys(params.dashboardData),
    strategyStatsCount: params.strategyStats.length,
    trendDataCount: params.trendData.length,
  });
  
  try {
    const res = await fetch(`${API_BASE}/api/ai/generate-report`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });

    const latency = Date.now() - startTime;

    if (!res.ok) {
      const errorBody = await res.json().catch(() => ({}));
      
      console.error(`❌ [geminiService] 请求失败 (${latency}ms)`);
      console.error('   HTTP状态:', res.status, res.statusText);
      console.error('   错误信息:', errorBody.error || '未知错误');
      console.error('   完整响应:', errorBody);
      
      throw new Error(errorBody.error || `AI 报告生成失败 (${res.status})`);
    }

    const data = await res.json();
    
    console.log(`✅ [geminiService] 成功收到响应 (${latency}ms)`);
    console.log('   报告长度:', data.report?.length || 0, '字符');
    
    return data;
  } catch (e) {
    const latency = Date.now() - startTime;
    
    if (!(e instanceof Error && e.message.includes('AI 报告生成失败'))) {
      console.error(`❌ [geminiService] 网络错误 (${latency}ms):`, e);
    }
    
    throw e;
  }
}