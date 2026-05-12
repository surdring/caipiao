import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { QimenData } from '../types';
import { X } from 'lucide-react';

export function QimenGrid({ qimen }: { qimen: QimenData['qimen'] }) {
  const [selectedCell, setSelectedCell] = useState<number | null>(null);

  const getGongName = (gong: number) => {
    switch(gong) {
      case 1: return "坎一宫 (正北)";
      case 8: return "艮八宫 (东北)";
      case 3: return "震三宫 (正东)";
      case 4: return "巽四宫 (东南)";
      case 9: return "离九宫 (正南)";
      case 2: return "坤二宫 (西南)";
      case 7: return "兑七宫 (正西)";
      case 6: return "乾六宫 (西北)";
      default: return "中宫";
    }
  };

  const elementsDetail = (gong: number) => {
    return [
      { label: "神盘", value: qimen.god_plate[gong], desc: "决定宏观精神状态与吉凶庇护。" },
      { label: "天盘", value: qimen.star_plate[gong], desc: "天时，象征外界大环境及宏观趋势。" },
      { label: "人盘", value: qimen.door_plate[gong], desc: "人事，指代吉凶状态及行动阻遇。" },
      { label: "地盘", value: qimen.earth_plate[gong], desc: "地利，表示基础条件与静止时的状态。" }
    ];
  };

  return (
    <div className="w-full max-w-lg mx-auto relative mt-8 mb-8">
       {/* Intersecting lines */}
       <div className="absolute inset-x-0 top-1/3 border-t border-q-accent/20" />
       <div className="absolute inset-x-0 top-2/3 border-t border-q-accent/20" />
       <div className="absolute inset-y-0 left-1/3 border-l border-q-accent/20" />
       <div className="absolute inset-y-0 left-2/3 border-l border-q-accent/20" />
       
       <div className="grid grid-cols-3 grid-rows-3 gap-8 p-4 relative z-10">
          {[4, 9, 2, 3, 5, 7, 8, 1, 6].map((gong) => (
            <div 
              key={gong} 
              onClick={() => setSelectedCell(gong)}
              className="flex flex-col items-center justify-center p-4 aspect-square text-center cursor-pointer hover:bg-q-accent/5 transition-colors relative group"
            >
               <div className="text-q-muted text-xs mb-1 opacity-60">
                 {getGongName(gong).split(' ')[0]}
               </div>
               <div className="text-q-heading text-lg mb-1 group-hover:scale-105 transition-transform">{qimen.god_plate[gong]}</div>
               <div className="text-q-body text-base mb-1 group-hover:scale-105 transition-transform">{qimen.star_plate[gong]} {qimen.door_plate[gong]}</div>
               <div className="text-q-accent font-semibold group-hover:scale-105 transition-transform">{qimen.earth_plate[gong]}</div>
            </div>
          ))}
       </div>

       <AnimatePresence>
         {selectedCell && (
           <motion.div 
             initial={{ opacity: 0, scale: 0.95 }}
             animate={{ opacity: 1, scale: 1 }}
             exit={{ opacity: 0, scale: 0.95 }}
             className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-full sm:w-[120%] bg-q-paper border border-q-border shadow-2xl p-6 z-50 rounded"
             style={{ willChange: 'transform, opacity' }}
           >
              <button 
                onClick={() => setSelectedCell(null)}
                className="absolute top-4 right-4 text-q-muted hover:text-q-heading"
              >
                <X className="w-5 h-5" />
              </button>
              <h4 className="text-lg text-q-heading border-b border-q-border pb-2 mb-4 font-semibold">{getGongName(selectedCell)} 局势详解</h4>
              <div className="flex flex-col gap-4">
                 {elementsDetail(selectedCell).map(el => (
                    <div key={el.label} className="text-sm">
                      <span className="font-semibold text-q-dark inline-block w-12">{el.label}</span>
                      <span className="text-q-accent font-medium mr-2">{el.value}</span>
                      <span className="text-q-body text-xs">{el.desc}</span>
                    </div>
                 ))}
                 <div className="mt-2 text-xs text-q-muted border-t border-q-border pt-3">
                   组合解析：{qimen.door_plate[selectedCell] !== '—' && qimen.god_plate[selectedCell] !== '—' ? `当${qimen.door_plate[selectedCell]}遇${qimen.star_plate[selectedCell]}，配合${qimen.earth_plate[selectedCell]}仪，暗示此时空内生机与动能汇织，易形成概率异常带。` : '中宫寄局，力量蓄积待发，多维交叠。'}
                 </div>
              </div>
           </motion.div>
         )}
       </AnimatePresence>

       {/* Overlay for when cell is selected */}
       <AnimatePresence>
         {selectedCell && (
           <motion.div 
             initial={{ opacity: 0 }} 
             animate={{ opacity: 1 }} 
             exit={{ opacity: 0 }} 
             className="fixed inset-0 z-40 bg-q-base/40 backdrop-blur-[2px]" 
             onClick={() => setSelectedCell(null)}
           />
         )}
       </AnimatePresence>
    </div>
  );
}