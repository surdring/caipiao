import { motion } from 'framer-motion';
import { BarChart3, Target, TrendingUp, CheckCircle2 } from 'lucide-react';
import { ReviewDashboardData } from '../types';

interface ReviewDashboardProps {
  data: ReviewDashboardData | null;
  loading: boolean;
}

export function ReviewDashboard({ data, loading }: ReviewDashboardProps) {
  if (loading || !data) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="bg-q-paper rounded p-5 animate-pulse">
            <div className="h-3 bg-q-muted/30 rounded w-16 mb-3" />
            <div className="h-7 bg-q-muted/20 rounded w-12" />
          </div>
        ))}
      </div>
    );
  }

  const cards = [
    { icon: BarChart3, label: '总推演期数', value: data.totalPredictions },
    { icon: CheckCircle2, label: '已开奖期数', value: data.matchedCount },
    { icon: TrendingUp, label: '平均红球命中率', value: `${data.avgRedHits}/6` },
    { icon: Target, label: '平均蓝球命中率', value: `${data.avgBlueHits}/1` },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
      {cards.map((card, i) => (
        <motion.div
          key={i}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.08, duration: 0.4 }}
          className="bg-q-paper rounded p-5 border border-q-border/30 shadow-sm"
        >
          <div className="flex items-center gap-2 mb-3">
            <card.icon className="w-4 h-4 text-q-accent stroke-[1.5]" />
            <span className="text-xs text-q-muted tracking-wide">{card.label}</span>
          </div>
          <span className="text-2xl text-q-heading font-medium">{card.value}</span>
        </motion.div>
      ))}
    </div>
  );
}