import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Calendar, Dna, FileBarChart, Save, Check, LayoutDashboard, History, Bookmark, Sparkles, ChevronDown, Activity } from 'lucide-react';
import { QimenData } from './types';
import { QimenGrid } from './components/QimenGrid';
import { Strategies } from './components/Strategies';
import { HistoryChart } from './components/HistoryChart';
import { SavedPredictions } from './components/SavedPredictions';
import { AIReview } from './components/AIReview';

export default function App() {
  const [date, setDate] = useState(() => new Date().toISOString().split('T')[0]);
  const [lotteryType, setLotteryType] = useState<'ssq' | 'lotto'>('ssq');
  const [data, setData] = useState<QimenData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveStatus, setSaveStatus] = useState<'idle'|'saving'|'saved'>('idle');
  const [activeTab, setActiveTab] = useState<'predict' | 'charts' | 'saved' | 'review'>('predict');

  useEffect(() => {
    // 仅在切换到predict tab时自动触发，日期/彩种变更需手动点击推演
  }, [activeTab]);

  const fetchData = async () => {
    setLoading(true);
    setData(null);
    setSaveStatus('idle');
    setError(null);
    try {
      const res = await fetch('/api/qimen/deduce', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ date, lotteryType })
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || body.detail || `请求失败 (${res.status})`);
      }
      const json = await res.json();
      setTimeout(() => {
        setData(json);
        setLoading(false);
      }, 800);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : '推演请求失败';
      setError(message);
      setLoading(false);
    }
  };

  const handleSave = async () => {
    if (!data || saveStatus === 'saved') return;
    setSaveStatus('saving');
    try {
      await fetch('/api/predictions/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ date, lotteryType, data })
      });
      setSaveStatus('saved');
    } catch(e) {
      console.error(e);
      setSaveStatus('idle');
    }
  };

  return (
    <div className="min-h-screen font-serif flex flex-col items-center bg-q-base py-10 px-4 md:px-6 text-q-body selection:bg-q-accent/20">
      <header className="w-full flex flex-col md:flex-row justify-between items-start md:items-end mb-12 px-4 gap-6">
        <div>
          <h1 className="text-4xl text-q-heading font-semibold tracking-wider mb-2">奇门遁甲</h1>
          <p className="text-q-body/70 text-sm tracking-widest">时空交错，流沙烁金·彩票研究</p>
        </div>

        <div className="flex flex-col gap-6 w-full md:w-auto">
          {/* Main Navigation Tabs */}
          <div className="flex gap-4 border-b border-q-border pb-2 text-sm justify-start md:justify-end">
             <button 
                onClick={() => setActiveTab('predict')} 
                className={`flex items-center gap-1.5 transition-colors ${activeTab === 'predict' ? 'text-q-accent border-b-2 border-q-accent -mb-[9px] pb-2' : 'text-q-body/60 hover:text-q-heading'}`}
             ><LayoutDashboard className="w-4 h-4 stroke-[1.5]"/> 时空推演</button>
             <button 
                onClick={() => setActiveTab('charts')} 
                className={`flex items-center gap-1.5 transition-colors ${activeTab === 'charts' ? 'text-q-accent border-b-2 border-q-accent -mb-[9px] pb-2' : 'text-q-body/60 hover:text-q-heading'}`}
             ><History className="w-4 h-4 stroke-[1.5]"/> 走势统计</button>
             <button 
                onClick={() => setActiveTab('saved')} 
                className={`flex items-center gap-1.5 transition-colors ${activeTab === 'saved' ? 'text-q-accent border-b-2 border-q-accent -mb-[9px] pb-2' : 'text-q-body/60 hover:text-q-heading'}`}
             ><Bookmark className="w-4 h-4 stroke-[1.5]"/> 归档记录</button>
             <button 
                onClick={() => setActiveTab('review')} 
                className={`flex items-center gap-1.5 transition-colors ${activeTab === 'review' ? 'text-q-accent border-b-2 border-q-accent -mb-[9px] pb-2' : 'text-q-body/60 hover:text-q-heading'}`}
             ><Sparkles className="w-4 h-4 stroke-[1.5]"/> AI 复盘</button>
          </div>

          {activeTab === 'predict' && (
             <div className="flex flex-wrap gap-6 items-center text-sm md:justify-end pb-4 border-b border-q-border/30">
              <div className="flex items-center gap-2 bg-q-paper/50 px-3 py-2 rounded">
                <Calendar className="w-4 h-4 text-q-accent stroke-[1.5]" />
                <input 
                  type="date" 
                  value={date} 
                  onChange={(e) => setDate(e.target.value)}
                  className="bg-transparent focus:outline-none text-q-heading cursor-pointer"
                />
                <ChevronDown className="w-3 h-3 text-q-body/40" />
              </div>
              <div className="flex items-center bg-q-paper/80 rounded-full p-1">
                 <button 
                    onClick={() => setLotteryType('ssq')}
                    className={`px-4 py-1.5 rounded-full text-sm transition-all ${lotteryType === 'ssq' ? 'bg-q-accent text-white font-medium shadow-sm' : 'text-q-body/70 hover:text-q-heading'}`}
                  >
                    双色球
                  </button>
                  <button 
                    onClick={() => setLotteryType('lotto')}
                    className={`px-4 py-1.5 rounded-full text-sm transition-all ${lotteryType === 'lotto' ? 'bg-q-accent text-white font-medium shadow-sm' : 'text-q-body/70 hover:text-q-heading'}`}
                  >
                    大乐透
                  </button>
              </div>
              <button 
                onClick={fetchData}
                disabled={loading}
                className="flex items-center gap-2 px-6 py-2.5 bg-q-accent text-white hover:bg-q-heading transition-all text-sm tracking-wider disabled:opacity-40 disabled:cursor-not-allowed rounded shadow-sm"
              >
                <Sparkles className="w-4 h-4 stroke-[1.5]" />
                {loading ? '推演中...' : '起局推演'}
              </button>
             </div>
          )}
        </div>
      </header>

      <main className="w-full relative min-h-[500px]">
        {activeTab === 'charts' && <HistoryChart />}
        {activeTab === 'saved' && <SavedPredictions />}
        {activeTab === 'review' && <AIReview />}
        {activeTab === 'predict' && (
          <AnimatePresence mode="wait">
            {loading ? (
               <motion.div
                 key="loading"
                 initial={{ opacity: 0 }}
                 animate={{ opacity: 1 }}
                 exit={{ opacity: 0 }}
                 className="absolute inset-0 flex flex-col items-center justify-center p-20"
               >
                  <motion.div
                    animate={{ scale: [1, 1.2, 1], opacity: [0.3, 0.8, 0.3] }}
                    transition={{ repeat: Infinity, duration: 2, ease: "easeInOut" }}
                    className="w-10 h-10 rounded-full border border-q-accent/50 mb-6"
                  />
                  <p className="text-q-muted tracking-widest text-sm font-light">正在起局排盘 / 检索参数...</p>
               </motion.div>
            ) : error ? (
               <motion.div
                 key="error"
                 initial={{ opacity: 0 }}
                 animate={{ opacity: 1 }}
                 className="absolute inset-0 flex flex-col items-center justify-center p-20"
               >
                  <p className="text-q-body/60 text-sm tracking-wide">{error}</p>
               </motion.div>
            ) : data ? (
              <motion.div 
                key="data"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.6, ease: "easeOut" }}
                className="w-full flex flex-col gap-16 pb-12"
              >
                
                <section className="bg-q-paper p-6 md:p-10 relative rounded shadow-sm">
                   <div className="absolute left-0 top-10 bottom-10 w-px bg-q-accent/40" />
                   
                   <div className="pl-4 md:pl-6">
                      <div className="flex justify-between items-start mb-2">
                        <h2 className="text-q-dark text-3xl font-semibold">{data.qimen.dun_type}{data.qimen.ju_number}局</h2>
                        <button 
                          onClick={handleSave}
                          className={`flex items-center gap-1.5 text-xs px-3 py-1.5 border transition-all rounded-sm
                            ${saveStatus === 'saved' 
                              ? 'border-green-800/30 text-green-800/80 bg-green-50/50' 
                              : 'border-q-accent/50 text-q-accent hover:bg-q-accent/5 hover:text-q-heading'
                            }`}
                        >
                           {saveStatus === 'saved' ? <><Check className="w-3.5 h-3.5"/> 已保存</> : 
                            saveStatus === 'saving' ? '保存中...' : 
                            <><Save className="w-3.5 h-3.5"/> 存入系统卷宗</>}
                        </button>
                      </div>
                      
                      <div className="flex flex-wrap gap-4 text-q-muted text-sm mb-6 font-light tracking-wide">
                        <span>{data.qimen.yuan}</span>
                        <span className="hidden md:inline">|</span>
                        <span>{data.qimen.solar_term}</span>
                        <span className="hidden md:inline">|</span>
                        <span>旬首 {data.qimen.xun_shou}</span>
                      </div>

                      <QimenGrid qimen={data.qimen} />
                   </div>
                </section>

                <section className="pl-4 md:pl-6 relative">
                   <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent/40" />
                   <h3 className="flex items-center gap-2 text-xl text-q-heading mb-6 font-medium">
                     <Activity className="w-5 h-5 text-q-accent/80" />
                     推演过程
                   </h3>
                   <div className="flex flex-col gap-3">
                     {data.processLog?.map((log) => (
                       <div key={log.step} className="flex items-start gap-3 text-sm">
                         <span className="text-q-accent font-mono text-xs bg-q-accent/5 px-1.5 py-0.5 rounded">{log.step}</span>
                         <div>
                           <span className="text-q-heading font-medium">{log.label}</span>
                           <span className="text-q-muted text-xs ml-2">{log.elapsed_ms} ms</span>
                           <p className="text-q-body/70 mt-0.5 text-xs leading-relaxed">{log.desc}</p>
                         </div>
                       </div>
                     ))}
                   </div>
                </section>

                <section className="pl-4 md:pl-6 relative">
                   <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent/40" />
                   <h3 className="flex items-center gap-2 text-xl text-q-heading mb-8 font-medium">
                     <FileBarChart className="w-5 h-5 text-q-accent/80" />
                     卡方统计检验结果 (Chi-Square)
                   </h3>
                   <div className="flex gap-12 mb-8">
                     <div className="flex flex-col gap-2">
                       <span className="text-q-muted text-xs tracking-wider border-b border-q-border/50 pb-1">Bonferroni P值 校正</span>
                       <span className="text-2xl text-q-dark">{data.stats.pAdjusted.toFixed(4)}</span>
                     </div>
                     <div className="flex flex-col gap-2">
                       <span className="text-q-muted text-xs tracking-wider border-b border-q-border/50 pb-1">Cramér's V 效应量</span>
                       <span className="text-2xl text-q-dark">{data.stats.cramersV.toFixed(4)}</span>
                     </div>
                   </div>
                   <div className="text-sm text-q-body leading-relaxed max-w-2xl bg-q-paper p-6 border-l-[3px] border-q-accent/40 shadow-sm">
                       {data.stats.pAdjusted >= 0.05 
                         ? "验证了彩票结果在奇门历法上的随机分布一致性，无显著异常积聚。"
                         : data.stats.cramersV < 0.1 
                           ? "存在统计显著差异，但效应量 Cramér's V 极小，实际可用意义有限。"
                           : "定位到异常分布的时间窗口，需要进一步检验验证是否为随机聚类或存在高维空间影响。"}
                   </div>
                </section>

                <section className="pl-4 md:pl-6 relative">
                   <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent/40" />
                   <h3 className="flex items-center gap-2 text-xl text-q-heading mb-8 font-medium">
                     <Dna className="w-5 h-5 text-q-accent/80" />
                     多维时空策略建议
                   </h3>
                   <Strategies strategies={data.strategies} />
                   <div className="mt-10 text-xs text-q-muted/60 max-w-2xl text-center md:text-left mx-auto md:mx-0 tracking-widest border-t border-q-border/30 pt-6">
                      【重要声明】
                      <br/>{data.disclaimer}
                   </div>
                </section>
              </motion.div>
            ) : (
               <motion.div
                 key="empty"
                 initial={{ opacity: 0 }}
                 animate={{ opacity: 1 }}
                 className="absolute inset-0 flex flex-col items-center justify-center"
               >
                  <div className="relative">
                    <svg className="w-32 h-32 text-q-accent/5" viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="1">
                      <circle cx="50" cy="50" r="45" />
                      <path d="M50 5 L50 95" />
                      <path d="M5 50 L95 50" />
                      <circle cx="50" cy="25" r="8" className="fill-current" />
                      <circle cx="50" cy="75" r="8" />
                      <path d="M25 50 Q35 35 50 35" />
                      <path d="M75 50 Q65 65 50 65" />
                    </svg>
                  </div>
                  <p className="mt-8 text-q-body/60 text-center max-w-sm leading-relaxed">
                    请选择日期和彩种，点击右上角「起局推演」开始排盘
                  </p>
               </motion.div>
            )}
          </AnimatePresence>
        )}
      </main>
    </div>
  );
}
