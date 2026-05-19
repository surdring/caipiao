import { useState, useEffect } from 'react';
import { SavedPredictionWithResult, StrategyHitResult, Strategy, NumberDetail } from '../types';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronDown, ChevronUp } from 'lucide-react';

interface NumberDetailsTableProps {
  details: NumberDetail[];
  title: string;
}

function NumberDetailsTable({ details, title }: NumberDetailsTableProps) {
  if (!details || details.length === 0) return null;
  return (
    <div className="mb-3">
      <span className="text-xs text-q-muted font-medium">{title}</span>
      <div className="mt-1 overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="border-b border-q-border/40">
              <th className="text-left py-1 px-2 text-q-muted font-medium">号码</th>
              <th className="text-right py-1 px-2 text-q-muted font-medium">得分</th>
              <th className="text-left py-1 px-2 text-q-muted font-medium">来源</th>
              <th className="text-left py-1 px-2 text-q-muted font-medium">维度明细</th>
            </tr>
          </thead>
          <tbody>
            {details.map((d) => (
              <tr key={d.number} className="border-b border-q-border/20 hover:bg-q-base/30">
                <td className="py-1 px-2 font-mono text-q-dark font-medium">{d.number}</td>
                <td className="py-1 px-2 text-right text-q-accent font-mono">{d.score.toFixed(2)}</td>
                <td className="py-1 px-2 text-q-body">{d.source}</td>
                <td className="py-1 px-2">
                  {d.dimensions.map((dim, i) => (
                    <span key={i} className="inline-block mr-1.5 mb-0.5 px-1.5 py-0.5 bg-q-base/60 rounded text-q-body" title={dim.desc}>
                      {dim.name}={dim.value.toFixed(dim.value < 1 ? 2 : 0)}
                    </span>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StrategyCard({ strategy, index }: { strategy: Strategy; index: number }) {
  const [expanded, setExpanded] = useState(false);
  const confidenceColor = strategy.confidence === 'high' ? 'text-q-accent' : strategy.confidence === 'medium' ? 'text-q-body' : 'text-q-muted';
  
  return (
    <div className="bg-q-base/40 p-4 rounded border border-q-border/20">
      <div className="flex items-center justify-between mb-3">
        <h5 className="text-sm font-semibold text-q-heading">{strategy.strategyName}</h5>
        <span className={`text-xs ${confidenceColor}`}>{strategy.confidence.toUpperCase()}</span>
      </div>
      
      <div className="flex flex-wrap gap-2 mb-3">
        {strategy.red.map((num, i) => (
          <span key={`r-${i}`} className="text-q-dark text-lg w-8 text-center">{num}</span>
        ))}
        <span className="text-q-muted mx-1">|</span>
        {strategy.blue.map((num, i) => (
          <span key={`b-${i}`} className="text-q-accent text-lg w-8 text-center">{num}</span>
        ))}
      </div>
      
      <p className="text-xs text-q-body mb-3">{strategy.reason}</p>
      
      <button 
        onClick={() => setExpanded(!expanded)}
        className="text-xs text-q-accent flex items-center gap-1 hover:text-q-heading transition-colors"
      >
        {expanded ? <>收起详解 <ChevronUp className="w-3 h-3" /></> : <>展开详解 <ChevronDown className="w-3 h-3" /></>}
      </button>
      
      <AnimatePresence>
        {expanded && (
          <motion.div 
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            <div className="text-xs text-q-dark leading-relaxed bg-q-base/30 p-3 border-l-2 border-q-accent/40 mt-3 rounded-r">
              {strategy.explanation}
            </div>
            {strategy.numberDetails && (strategy.numberDetails.red.length > 0 || strategy.numberDetails.blue.length > 0) && (
              <div className="mt-3">
                <h6 className="text-xs text-q-heading font-semibold mb-2">号码评分明细</h6>
                <NumberDetailsTable details={strategy.numberDetails.red} title="红球" />
                {strategy.numberDetails.blue.length > 0 && (
                  <NumberDetailsTable details={strategy.numberDetails.blue} title="蓝球" />
                )}
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function SavedPredictions() {
  const [records, setRecords] = useState<SavedPredictionWithResult[]>([]);
  const [filterType, setFilterType] = useState<'all' | 'ssq' | 'lotto'>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [expandedStrategies, setExpandedStrategies] = useState<Record<number, boolean>>({});

  useEffect(() => {
    fetch('/api/predictions/with-results')
      .then(res => {
        if (!res.ok) {
          throw new Error('归档数据加载失败');
        }
        return res.json();
      })
      .then(res => {
        setRecords(res);
        setLoading(false);
      })
      .catch(err => {
        setError(err instanceof Error ? err.message : '网络异常，请稍后重试');
        setLoading(false);
      });
  }, []);

  const filtered = records.filter(r => filterType === 'all' || r.lotteryType === filterType);

  return (
    <motion.div 
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="w-full relative"
    >
      <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent opacity-50" />
      <div className="pl-6">
          <div className="flex gap-6 mb-8 text-sm border-b border-q-border pb-4 w-full">
            <button onClick={() => setFilterType('all')} className={filterType === 'all' ? 'text-q-accent border-b border-q-accent pb-1 -mb-[17px]' : 'text-q-muted hover:text-q-heading transition-colors'}>全部归档</button>
            <button onClick={() => setFilterType('ssq')} className={filterType === 'ssq' ? 'text-q-accent border-b border-q-accent pb-1 -mb-[17px]' : 'text-q-muted hover:text-q-heading transition-colors'}>双色球</button>
            <button onClick={() => setFilterType('lotto')} className={filterType === 'lotto' ? 'text-q-accent border-b border-q-accent pb-1 -mb-[17px]' : 'text-q-muted hover:text-q-heading transition-colors'}>大乐透</button>
          </div>

          {error ? (
            <div className="text-q-body/60 py-20 text-sm tracking-wide text-center">{error}</div>
          ) : loading ? (
            <div className="text-q-muted py-20 text-sm tracking-wide">读取卷宗...</div>
          ) : filtered.length === 0 ? (
            <div className="text-q-muted py-20 text-sm italic">暂无保存的推演记录。</div>
          ) : (
            <div className="flex flex-col gap-6">
              {filtered.map(record => {
                 const bestStrategy = record.strategies.find(s => s.strategy === 'strategy_5') || record.strategies[0];
                 const isExpanded = expandedId === record.id;
                 const qimen = record.qimen || { dun_type: '', ju_number: 0, yuan: '', solar_term: '', xun_shou: '' };
                 const dunType = qimen.dun_type || '';
                 const juNumber = qimen.ju_number || 0;

                 return (
                 <div key={record.id}>
                   <div 
                     onDoubleClick={() => setExpandedId(isExpanded ? null : record.id)}
                     className="bg-q-paper p-6 rounded shadow-sm hover:shadow-md transition-shadow cursor-pointer"
                     title="双击展开完整策略明细"
                   >
                    <div className="grid grid-cols-1 lg:grid-cols-[200px_1fr_1fr] gap-6">
                      {/* 左侧：日期和奇门信息 */}
                      <div className="space-y-3">
                        <div className="flex items-end gap-2">
                            <span className="text-xl text-q-dark font-semibold">{record.date}</span>
                            <span className="text-xs text-q-accent bg-q-accent/10 px-2 py-0.5 rounded-sm tracking-wider whitespace-nowrap">
                              {record.lotteryType === 'ssq' ? '双色球' : '大乐透'}
                            </span>
                        </div>
                        <div className="text-xs text-q-body space-y-1 leading-relaxed">
                            <div className="font-medium text-q-heading">{dunType}{juNumber}局</div>
                            <div>{qimen.yuan} · {qimen.solar_term}</div>
                            <div className="text-q-muted">旬首 {qimen.xun_shou}</div>
                        </div>
                      </div>

                      {/* 中间：策略号码 */}
                      <div className="border-l border-q-border/20 pl-6 space-y-3">
                        <div className="text-xs text-q-muted font-medium uppercase tracking-wider">{bestStrategy.strategyName}</div>
                        {bestStrategy ? (
                          <>
                            <div className="flex flex-wrap gap-x-3 gap-y-1 items-baseline">
                              {bestStrategy.red.map((n, i) => (
                                <span key={`r${i}`} className="text-q-dark text-lg w-7 text-center inline-block">{n}</span>
                              ))}
                              <span className="text-q-accent font-bold mx-1">|</span>
                              {bestStrategy.blue.map((n, i) => (
                                <span key={`b${i}`} className="text-q-accent text-lg w-7 text-center inline-block font-medium">{n}</span>
                              ))}
                            </div>
                            {bestStrategy.reason && (
                              <p className="text-xs text-q-body/80 line-clamp-2">{bestStrategy.reason}</p>
                            )}
                          </>
                        ) : (
                          <span className="text-sm text-q-muted">无此记录</span>
                        )}
                      </div>

                      {/* 右侧：开奖结果 */}
                      <div className="border-l border-q-border/20 pl-6 space-y-3">
                        {record.result ? (
                          <>
                            <div className="flex items-center justify-between">
                              <div className="text-xs text-q-muted font-medium">开奖号码</div>
                              {record.review && (
                                <button
                                  onClick={async (e) => {
                                    e.stopPropagation();
                                    try {
                                      await fetch(`/api/predictions/${record.id}/review`, { method: 'POST' });
                                      window.location.reload();
                                    } catch { }
                                  }}
                                  className="text-xs text-q-accent/70 hover:text-q-accent transition-colors"
                                >
                                  重新复盘
                                </button>
                              )}
                            </div>
                            <div className="flex flex-wrap gap-x-3 gap-y-1 items-baseline">
                              {record.result.reds.map((n: string, i: number) => (
                                <span key={`lr${i}`} className="text-q-dark text-lg w-7 text-center inline-block font-mono">{n}</span>
                              ))}
                              <span className="text-q-accent font-bold mx-1">|</span>
                              {record.result.blues.map((n: string, i: number) => (
                                <span key={`lb${i}`} className="text-q-accent text-lg w-7 text-center inline-block font-mono font-medium">{n}</span>
                              ))}
                            </div>
                            {record.review && (
                              <div className="space-y-1 pt-2 border-t border-q-border/15">
                                <div className="text-xs text-q-heading font-medium">
                                  命中: 红{record.review.totalRedHits}/6 蓝{record.review.totalBlueHits}/1
                                </div>
                                {record.review.reviewSummary && (
                                  <p className="text-xs text-q-body/70 line-clamp-2">{record.review.reviewSummary}</p>
                                )}
                              </div>
                            )}
                          </>
                        ) : (
                          <div className="text-xs text-q-muted italic py-4">等待开奖...</div>
                        )}
                      </div>
                    </div>
                   </div>
                   
                   <AnimatePresence>
                     {isExpanded && (
                       <motion.div
                         initial={{ opacity: 0, height: 0 }}
                         animate={{ opacity: 1, height: 'auto' }}
                         exit={{ opacity: 0, height: 0 }}
                         className="overflow-hidden"
                       >
                         <div className="bg-q-paper border-t border-q-border/20 p-6 mt-2 rounded-b">
                           <h4 className="text-q-heading font-semibold mb-4 text-sm tracking-wide flex items-center gap-2">
                             <span className="w-1.5 h-1.5 bg-q-accent rounded-full"></span>
                             多维时空策略建议
                           </h4>
                           <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                             {record.strategies.map((strategy: Strategy, idx: number) => (
                              <div key={strategy.group}>
                                <StrategyCard strategy={strategy} index={idx} />
                              </div>
                            ))}
                           </div>
                           <div className="mt-4 text-center">
                             <button 
                               onClick={() => setExpandedId(null)}
                               className="text-xs text-q-accent hover:text-q-heading transition-colors"
                             >
                               收起明细
                             </button>
                           </div>
                         </div>
                       </motion.div>
                     )}
                   </AnimatePresence>
                 </div>
               )
              })}
            </div>
          )}
      </div>
    </motion.div>
  );
}