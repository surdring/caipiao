import { useState } from 'react';
import { Strategy, NumberDetail } from '../types';
import { ThumbsUp, ThumbsDown, ChevronDown, ChevronUp } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

interface StrategiesProps {
  strategies: Strategy[];
}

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

export function Strategies({ strategies }: StrategiesProps) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<Record<number, boolean>>({});

  const handleFeedback = async (group: number, isHelpful: boolean) => {
    setFeedback(prev => ({ ...prev, [group]: isHelpful }));
    // In a fully integrated app with predictionId tracking, we would pass
    // predictionId here to properly link the feedback
    try {
      await fetch('/api/predictions/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ predictionId: 1, strategyGroup: group, isHelpful }) // hardcode pred ID for mock
      });
    } catch(e) {
      console.error("Feedback failed", e);
    }
  };

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      {strategies.map((strategy) => (
        <div key={strategy.group} className="bg-q-paper p-6 relative group flex flex-col hover:shadow-sm transition-shadow">
          <div className="absolute top-0 right-0 p-3 text-xs text-q-muted group-hover:text-q-accent transition-colors">
            {strategy.confidence.toUpperCase()}
          </div>
          <h4 className="text-q-heading font-semibold mb-4 text-sm tracking-wide border-b border-q-border pb-2 w-max">
             {strategy.strategyName}
          </h4>
          
          <div 
             className="flex flex-wrap gap-2 mb-4 cursor-pointer hover:opacity-80 transition-opacity" 
             onClick={() => setExpanded(expanded === strategy.group ? null : strategy.group)}
             title="点击展开详解"
          >
            {strategy.red.map((num, i) => (
              <span key={`r-${i}`} className="text-q-dark text-lg w-8 text-center">{num}</span>
            ))}
            <span className="text-q-muted mx-1">|</span>
            {strategy.blue.map((num, i) => (
              <span key={`b-${i}`} className="text-q-accent text-lg w-8 text-center">{num}</span>
            ))}
          </div>
          
          <p className="text-xs text-q-body font-medium leading-relaxed mb-4">
            {strategy.reason}
          </p>

          <AnimatePresence>
            {expanded === strategy.group && (
               <motion.div 
                 initial={{ opacity: 0, height: 0 }}
                 animate={{ opacity: 1, height: 'auto' }}
                 exit={{ opacity: 0, height: 0 }}
                 className="overflow-hidden"
               >
                 <div className="text-xs text-q-dark leading-relaxed bg-q-base/50 p-4 border-l-2 border-q-accent/40 mb-4 rounded-r">
                   {strategy.explanation}
                 </div>
                 {/* 号码评分明细表 */}
                 {strategy.numberDetails && (strategy.numberDetails.red.length > 0 || strategy.numberDetails.blue.length > 0) && (
                   <div className="mb-4">
                     <h5 className="text-xs text-q-heading font-semibold mb-2">号码评分明细</h5>
                     <NumberDetailsTable details={strategy.numberDetails.red} title="红球" />
                     {strategy.numberDetails.blue.length > 0 && (
                       <NumberDetailsTable details={strategy.numberDetails.blue} title="蓝球" />
                     )}
                   </div>
                 )}
               </motion.div>
            )}
          </AnimatePresence>

          <div className="mt-auto pt-4 flex items-center justify-between border-t border-q-border/30">
             <button 
                onClick={() => setExpanded(expanded === strategy.group ? null : strategy.group)}
                className="text-xs text-q-accent flex items-center gap-1 hover:text-q-heading transition-colors"
             >
                {expanded === strategy.group ? <>收起详解 <ChevronUp className="w-3 h-3" /></> : <>展开详解 <ChevronDown className="w-3 h-3" /></>}
             </button>

             <div className="flex gap-2">
                <button 
                  onClick={() => handleFeedback(strategy.group, true)}
                  className={`p-1.5 rounded-full transition-colors ${feedback[strategy.group] === true ? 'bg-q-accent/20 text-q-heading' : 'text-q-muted hover:bg-q-accent/10 hover:text-q-body'}`}
                  title="此策略有帮助"
                >
                   <ThumbsUp className="w-3.5 h-3.5" />
                </button>
                <button 
                  onClick={() => handleFeedback(strategy.group, false)}
                  className={`p-1.5 rounded-full transition-colors ${feedback[strategy.group] === false ? 'bg-q-accent/20 text-q-heading' : 'text-q-muted hover:bg-q-accent/10 hover:text-q-body'}`}
                  title="此策略无帮助"
                >
                   <ThumbsDown className="w-3.5 h-3.5" />
                </button>
             </div>
          </div>
        </div>
      ))}
    </div>
  );
}