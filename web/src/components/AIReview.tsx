import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Sparkles, Settings, X, Loader2, Save, Check, Bookmark } from 'lucide-react';
import { ReviewDashboardData, StrategyStats, TrendPoint, ReviewDetail } from '../types';
import { ReviewDashboard } from './ReviewDashboard';
import { StrategyTrendChart } from './StrategyTrendChart';
import { StrategyCompareTable } from './StrategyCompareTable';
import { AIReviewReport } from './AIReviewReport';
import { ReviewDetailList } from './ReviewDetailList';
import { ModelConfig, useModelConfig } from './model-config';
import { generateAIReport } from '../services/geminiService';
import { useToast, ToastContainer } from './Toast';

export function AIReview() {
  const [lotteryFilter, setLotteryFilter] = useState<'all' | 'ssq' | 'lotto'>('all');
  const [rangeFilter, setRangeFilter] = useState<number>(30);
  const [dashboardData, setDashboardData] = useState<ReviewDashboardData | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [strategyStats, setStrategyStats] = useState<StrategyStats[]>([]);
  const [trendData, setTrendData] = useState<TrendPoint[]>([]);
  const [details, setDetails] = useState<ReviewDetail[]>([]);
  const [report, setReport] = useState<string>('');
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isEmpty, setIsEmpty] = useState(false);
  const [modelModalOpen, setModelModalOpen] = useState(false);
  const [aiGenerating, setAiGenerating] = useState(false);
  const [hasLoadedReport, setHasLoadedReport] = useState(false);
  const [hasInitialLoaded, setHasInitialLoaded] = useState(false);
  const [savingReport, setSavingReport] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved'>('idle');
  const [lastSavedReportHash, setLastSavedReportHash] = useState<string | null>(null);
  const [reportSource, setReportSource] = useState<'database' | 'generated' | null>(null);
  const lastSavedHashRef = useRef<string | null>(null); // 用于实时追踪，避免闭包问题
  const savedReportHashRef = useRef<string | null>(null); // 追踪数据库中已保存的报告哈希，不受生成新报告影响
  
  const toast = useToast();

  const modelConfig = useModelConfig();

  const lotteryParam = lotteryFilter === 'all' ? '' : lotteryFilter;

  useEffect(() => {
    fetchAllData();
    fetchReport();
  }, [lotteryFilter, rangeFilter]);

  const fetchAllData = async () => {
    if (!hasInitialLoaded) {
      setDashboardLoading(true);
    }
    setError(null);
    
    try {
      const [dashboardRes, trendRes, statsRes, detailsRes] = await Promise.all([
        fetch(`/api/review/summary?lottery_type=${lotteryParam}`),
        fetch(`/api/review/trend?lottery_type=${lotteryParam}&window=${rangeFilter}`),
        fetch(`/api/review/strategy-stats?lottery_type=${lotteryParam}`),
        fetch(`/api/review/detail?lottery_type=${lotteryParam}&page=1&size=20`),
      ]);

      if (dashboardRes.ok) {
        const data = await dashboardRes.json();
        if (data.totalPredictions === 0) {
          setIsEmpty(true);
        } else {
          setIsEmpty(false);
        }
        setDashboardData(data);
      }

      if (trendRes.ok) {
        const data = await trendRes.json();
        setTrendData(data);
      }

      if (statsRes.ok) {
        const data = await statsRes.json();
        setStrategyStats(data);
      }

      if (detailsRes.ok) {
        const data = await detailsRes.json();
        setDetails(data.items || []);
      }

      setHasInitialLoaded(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载数据失败');
    } finally {
      setDashboardLoading(false);
    }
  };

  const fetchReport = async () => {
    if (!hasLoadedReport) {
      setReportLoading(true);
    }
    setReportError(null);
    try {
      const res = await fetch(`/api/review/report?lottery_type=${lotteryParam}`);
      if (res.ok) {
        const data = await res.json();
        const newReport = data.report || '';
        setReport(newReport);
        setHasLoadedReport(true);
        
        // 追踪报告来源和已保存状态
        if (data.source === 'database' && newReport) {
          const hash = simpleHash(newReport);
          setReportSource('database');
          setLastSavedReportHash(hash);
          lastSavedHashRef.current = hash; // 同步更新 ref
          savedReportHashRef.current = hash; // 记录数据库中已保存的报告
        } else {
          setReportSource('generated');
          // 新生成的报告，清除已保存标记（除非内容恰好相同）
          if (lastSavedHashRef.current && simpleHash(newReport) === lastSavedHashRef.current) {
            // 内容相同，保持已保存状态
            setLastSavedReportHash(lastSavedHashRef.current);
          } else {
            // 新报告，允许保存（不修改 lastSavedReportHash）
          }
        }
      }
    } catch {
      // ignore
    } finally {
      setReportLoading(false);
    }
  };

  // 简单的字符串哈希函数（用于比较报告是否变化）
  const simpleHash = (str: string): string => {
    let hash = 0;
    for (let i = 0; i < str.length; i++) {
      const char = str.charCodeAt(i);
      hash = ((hash << 5) - hash) + char;
      hash = hash & hash; // Convert to 32bit integer
    }
    return hash.toString(36); // 转为base36字符串，更短
  };

  const handleAIGenerate = async () => {
    const { effectiveConfig } = modelConfig;
    
    console.group('🤖 [AI复盘] 开始生成报告');
    console.log('📋 模型配置:', {
      providerId: modelConfig.activeProviderId,
      model: effectiveConfig.model,
      baseUrl: effectiveConfig.baseUrl?.replace(/\/v1$/, '/...'),
      hasApiKey: !!effectiveConfig.apiKey,
      apiKeyLength: effectiveConfig.apiKey?.length || 0,
    });
    console.log('📊 数据参数:', {
      lotteryType: lotteryParam,
      dashboardData: dashboardData ? '✅ 已加载' : '❌ 未加载',
      strategyStatsCount: strategyStats.length,
      trendDataCount: trendData.length,
    });

    if (!effectiveConfig.model) {
      console.warn('⚠️ [AI复盘] 未配置模型，打开配置窗口');
      setModelModalOpen(true);
      console.groupEnd();
      return;
    }

    const startTime = Date.now();
    setAiGenerating(true);
    setReportError(null);
    
    // 重置保存状态（新生成的报告需要重新判断是否需要保存）
    setSaveStatus('idle');
    setSavingReport(false);
    setReportSource('generated');
    lastSavedHashRef.current = null; // 重置 ref，允许新报告被保存
    // 注意：不重置 lastSavedReportHash state，以便按钮能正确显示状态

    try {
      console.log('🚀 [AI复盘] 发送请求到 /api/ai/generate-report...');
      
      const result = await generateAIReport({
        providerId: modelConfig.activeProviderId,
        apiKey: effectiveConfig.apiKey,
        baseUrl: effectiveConfig.baseUrl,
        model: effectiveConfig.model,
        lotteryType: lotteryParam,
        dashboardData: dashboardData as unknown as Record<string, unknown>,
        strategyStats: strategyStats as unknown as Record<string, unknown>[],
        trendData: trendData as unknown as Record<string, unknown>[],
      });

      const latency = Date.now() - startTime;
      console.log(`✅ [AI复盘] 报告生成成功 (${latency}ms)`);
      console.log('📄 报告长度:', result.report.length, '字符');
      console.log('📝 报告预览:', result.report.substring(0, 200) + (result.report.length > 200 ? '...' : ''));
      
      setReport(result.report);
    } catch (e) {
      const latency = Date.now() - startTime;
      console.error(`❌ [AI复盘] 生成失败 (${latency}ms):`, e);
      setReportError(e instanceof Error ? e.message : 'AI 报告生成失败');
    } finally {
      setAiGenerating(false);
      console.groupEnd();
    }
  };

  const handleSaveReport = async () => {
    if (!report || savingReport) return;
    
    // 检查是否是同一份报告（防止重复保存）
    const currentReportHash = simpleHash(report);
    
    console.log('🔍 [AI复盘] 保存检查:', {
      hasReport: !!report,
      reportLength: report?.length,
      currentHash: currentReportHash,
      savedHashState: lastSavedReportHash,
      savedHashRef: lastSavedHashRef.current,
      isSameWithRef: currentReportHash === lastSavedHashRef.current,
      isSameWithState: currentReportHash === lastSavedReportHash,
      saveStatus: saveStatus,
      isSaving: savingReport
    });
    
    if (currentReportHash === lastSavedHashRef.current && lastSavedHashRef.current !== null) {
      console.log('⚠️ [AI复盘] 报告已保存，跳过');
      toast.info('ℹ️ 这份报告已经保存过了', 3000);
      return;
    }
    
    console.log('💾 [AI复盘] 保存报告到数据库');
    setSavingReport(true);
    setSaveStatus('saving');
    toast.info('正在保存报告到数据库...');
    
    const startTime = Date.now();
    
    try {
      const { effectiveConfig } = modelConfig;
      
      const res = await fetch('/api/review/report', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lottery_type: lotteryParam,
          report: report,
          model: effectiveConfig.model || null,
          provider: modelConfig.activeProviderId || null,
        }),
      });
      
      // 处理非 JSON 响应或错误状态码
      let data;
      try {
        data = await res.json();
      } catch (parseError) {
        console.error('❌ [AI复盘] 解析响应失败:', parseError);
        throw new Error(`服务器返回异常 (HTTP ${res.status})`);
      }
      
      const latency = Date.now() - startTime;
      
      console.log('📡 [AI复盘] 保存API响应:', {
        status: res.status,
        ok: res.ok,
        data: data
      });
      
      if (!res.ok) {
        // 处理 FastAPI 验证错误 (422) 和其他 HTTP 错误
        const errorMessage = data.detail 
          ? Array.isArray(data.detail) 
            ? data.detail.map((d: any) => d.msg || d.message).join('; ')
            : data.detail
          : data.error || data.message || `HTTP ${res.status} 错误`;
        
        throw new Error(errorMessage);
      }
      
      if (data.success) {
        console.log(`✅ [AI复盘] 报告保存成功 (${latency}ms):`, data.message);
        
        // 保存成功，更新状态（同时更新 state 和 ref）
        setLastSavedReportHash(currentReportHash);
        lastSavedHashRef.current = currentReportHash; // 立即更新 ref
        savedReportHashRef.current = currentReportHash; // 记录数据库中已保存的报告
        setReportSource('database');
        
        const typeLabel = {
          'ssq': '双色球',
          'lotto': '大乐透',
          'all': '全部彩种'
        }[lotteryParam || 'all'] || '未知';
        
        toast.success(
          `✅ 报告已成功保存！\n📊 彩种：${typeLabel}\n📝 字数：${data.report_length?.toLocaleString()} 字\n⏱️ 耗时：${(latency / 1000).toFixed(1)}s`,
          4000
        );
        
        setSaveStatus('saved');
        
        console.log('✅ [AI复盘] 状态已更新:', {
          savedHash: currentReportHash,
          previousHash: lastSavedReportHash,
          refValue: lastSavedHashRef.current,
          source: 'database'
        });
        
        // 注意：不再使用 setTimeout 重置状态
        // 按钮会根据 isAlreadySaved (哈希比较) 保持灰色禁用状态
        // 只有当生成新报告时才会重置
      } else {
        // 后端返回 success: false（如数据库错误）
        const errorMsg = data.error || data.message || '保存失败，请检查后端日志';
        console.error('❌ [AI复盘] 后端返回失败:', errorMsg);
        throw new Error(errorMsg);
      }
    } catch (e) {
      const latency = Date.now() - startTime;
      const errorMsg = e instanceof Error ? e.message : '未知错误';
      
      console.error(`❌ [AI复盘] 保存失败 (${latency}ms):`, errorMsg);
      
      // 根据错误类型显示不同的提示
      if (errorMsg.includes('422') || errorMsg.includes('field required') || errorMsg.includes('validation')) {
        toast.error(
          `❌ 请求数据格式错误\n${errorMsg}\n\n请刷新页面后重试`,
          6000
        );
      } else if (errorMsg.includes('网络') || errorMsg.includes('连接')) {
        toast.error(
          `❌ 网络错误：无法连接到服务器\n请检查网络连接后重试`,
          5000
        );
      } else {
        toast.error(
          `❌ 保存失败：${errorMsg}`,
          5000
        );
      }
      
      setSaveStatus('idle');
    } finally {
      setSavingReport(false);
    }
  };

  const handleLoadSavedReport = async () => {
    console.log('📖 [AI复盘] 加载已保存报告');
    setReportLoading(true);
    try {
      const res = await fetch(`/api/review/report?lottery_type=${lotteryParam}`);
      if (res.ok) {
        const data = await res.json();
        const savedReport = data.report || '';
        if (savedReport && data.source === 'database') {
          setReport(savedReport);
          const hash = simpleHash(savedReport);
          setLastSavedReportHash(hash);
          lastSavedHashRef.current = hash;
          savedReportHashRef.current = hash;
          setReportSource('database');
          toast.success('✅ 已加载已保存的报告', 3000);
        } else {
          toast.info('ℹ️ 数据库中没有已保存的报告', 3000);
        }
      }
    } catch {
      toast.error('❌ 加载已保存报告失败', 3000);
    } finally {
      setReportLoading(false);
    }
  };

  return (
    <div className="w-full">
      <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent opacity-50" />
      <div className="pl-6">
        {/* Filters */}
        <div className="flex flex-wrap gap-3 mb-8 items-center">
          <div className="flex bg-q-paper rounded-full p-0.5 border border-q-border/30 mr-4">
            {(['all', 'ssq', 'lotto'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setLotteryFilter(t)}
                className={`px-4 py-1.5 rounded-full text-xs transition-all ${
                  lotteryFilter === t
                    ? 'bg-q-accent text-white font-medium shadow-sm'
                    : 'text-q-body/70 hover:text-q-heading'
                }`}
              >
                {t === 'all' ? '全部' : t === 'ssq' ? '双色球' : '大乐透'}
              </button>
            ))}
          </div>

          <div className="flex gap-1 bg-q-paper rounded-full p-0.5 border border-q-border/30">
            {[
              { value: 30, label: '近30期' },
              { value: 50, label: '近50期' },
              { value: 100, label: '近100期' },
              { value: 9999, label: '全部' },
            ].map((r) => (
              <button
                key={r.value}
                onClick={() => setRangeFilter(r.value)}
                className={`px-3 py-1.5 rounded-full text-xs transition-all ${
                  rangeFilter === r.value
                    ? 'bg-q-accent text-white font-medium shadow-sm'
                    : 'text-q-body/70 hover:text-q-heading'
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>

          <div className="ml-auto flex items-center gap-2">
            <button
              onClick={() => setModelModalOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs border border-q-border/40 rounded-full text-q-body/70 hover:text-q-heading hover:border-q-accent/40 transition-all"
            >
              <Settings className="w-3.5 h-3.5" />
              模型配置
            </button>
            <button
              onClick={handleAIGenerate}
              disabled={aiGenerating}
              className="flex items-center gap-1.5 px-4 py-1.5 text-xs bg-q-accent text-white rounded-full hover:bg-q-heading transition-all disabled:opacity-50"
            >
              {aiGenerating ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  AI 分析中...
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5" />
                  AI 生成报告
                </>
              )}
            </button>
            {report && (() => {
              // 判断当前报告是否与已保存的报告相同（优先使用 ref）
              const currentHash = simpleHash(report);
              const isAlreadySaved = currentHash === lastSavedHashRef.current || 
                                    (lastSavedHashRef.current !== null && currentHash === lastSavedReportHash);
              
              console.log('🎨 [AI复盘] 按钮状态:', {
                currentHash,
                refValue: lastSavedHashRef.current,
                stateValue: lastSavedReportHash,
                isAlreadySaved,
                reportSource
              });
              
              return (
                <button
                  onClick={handleSaveReport}
                  disabled={savingReport || isAlreadySaved || !report}
                  className={`flex items-center gap-1.5 px-3 py-1.5 text-xs border rounded-full transition-all ${
                    isAlreadySaved
                      ? 'border-gray-300/50 text-gray-500 bg-gray-100/60 cursor-not-allowed opacity-70'
                      : saveStatus === 'saving'
                        ? 'border-q-accent/40 text-q-accent bg-q-accent/10'
                        : 'border-q-accent text-white bg-q-accent hover:bg-q-heading shadow-sm hover:shadow-md'
                  } disabled:opacity-80`}
                >
                  {savingReport ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      保存中...
                    </>
                  ) : isAlreadySaved ? (
                    <>
                      <Check className="w-3.5 h-3.5" />
                      {reportSource === 'database' ? '已从数据库加载' : '已保存'}
                    </>
                  ) : (
                    <>
                      <Save className="w-3.5 h-3.5" />
                      保存报告
                    </>
                  )}
                </button>
              );
            })()}
            {savedReportHashRef.current !== null && reportSource !== 'database' && (
              <button
                onClick={handleLoadSavedReport}
                disabled={reportLoading}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs border border-q-border/40 rounded-full text-q-body/70 hover:text-q-accent hover:border-q-accent/40 transition-all disabled:opacity-50"
              >
                <Bookmark className="w-3.5 h-3.5" />
                加载已保存报告
              </button>
            )}
          </div>
        </div>

        {/* Dashboard */}
        <ReviewDashboard data={dashboardData} loading={dashboardLoading} />

        {/* Strategy Trend Chart */}
        <section className="bg-q-paper rounded p-6 border border-q-border/20 mb-8">
          <h3 className="text-q-heading text-sm font-semibold mb-4 flex items-center gap-2">
            <span className="w-1.5 h-1.5 bg-q-accent rounded-full" />
            各策略命中数趋势
          </h3>
          <StrategyTrendChart data={trendData} loading={!hasInitialLoaded} />
        </section>

        {/* Strategy Compare Table */}
        <StrategyCompareTable stats={strategyStats} loading={!hasInitialLoaded} />

        {/* AI Report */}
        <section className="mb-8">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-q-heading text-sm font-semibold flex items-center gap-2">
              <span className="w-1.5 h-1.5 bg-q-accent rounded-full" />
              AI 复盘分析报告
            </h3>
            <div className="flex items-center gap-2">
              {modelConfig.effectiveConfig.model && (
                <span className="text-xs text-q-muted">
                  模型: {modelConfig.effectiveConfig.model}
                </span>
              )}
            </div>
          </div>
          {aiGenerating ? (
            <div className="bg-q-paper rounded p-6 border border-q-border/20 flex flex-col items-center gap-3">
              <Loader2 className="w-6 h-6 text-q-accent animate-spin" />
              <span className="text-sm text-q-muted">AI 正在分析数据并生成报告...</span>
            </div>
          ) : reportError ? (
            <div className="bg-q-paper rounded p-6 border border-q-border/20">
              <div className="text-sm text-red-600/70 bg-red-50/30 p-4 rounded border border-red-200/30">
                {reportError}
              </div>
            </div>
          ) : (
            <AIReviewReport report={report} loading={reportLoading} />
          )}
        </section>

        {/* Detail List */}
        <ReviewDetailList
          details={details}
          loading={!hasInitialLoaded}
          hasMore={false}
          onLoadMore={() => {}}
        />

        {/* Disclaimer */}
        <div className="text-xs text-q-muted/60 text-center tracking-widest border-t border-q-border/30 pt-6 mt-8">
          【重要声明】
          <br />
          彩票为独立随机事件，历史统计异常不等于未来预测有效。本复盘报告仅供研究参考，不构成任何投注建议。
        </div>
      </div>

      {/* Model Config Modal */}
      {modelModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/20">
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="bg-q-paper rounded-lg shadow-xl border border-q-border/30 w-full max-w-md mx-4"
          >
            <div className="flex items-center justify-between px-5 py-4 border-b border-q-border/20">
              <h3 className="text-sm font-semibold text-q-heading flex items-center gap-2">
                <Settings className="w-4 h-4 text-q-accent/70" />
                AI 模型配置
              </h3>
              <button
                onClick={() => setModelModalOpen(false)}
                className="text-q-muted hover:text-q-heading transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5">
              <ModelConfig
                config={modelConfig}
                variant="modal-content"
                onDone={() => setModelModalOpen(false)}
              />
            </div>
          </motion.div>
        </div>
      )}
      
      <ToastContainer toasts={toast.toasts} onClose={toast.removeToast} />
    </div>
  );
}