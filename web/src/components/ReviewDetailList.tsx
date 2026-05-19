import { ReviewDetail, StrategyHitResult } from '../types';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { useState } from 'react';

interface Props {
  details: ReviewDetail[];
  loading?: boolean;
  hasMore: boolean;
  onLoadMore: () => void;
}

function HitBadge({ hits, total, label }: { hits: number; total: number; label: string }) {
  const isGood = hits > 0;
  return (
    <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded ${
      isGood ? 'bg-q-accent/10 text-q-accent' : 'bg-q-border/20 text-q-muted'
    }`}>
      {label} {hits}/{total}
    </span>
  );
}

interface StrategyHitRowProps {
  hit: StrategyHitResult;
}

function StrategyHitRow({ hit }: StrategyHitRowProps) {
  return (
    <div className="flex items-center justify-between py-1.5 text-xs border-b border-q-border/10 last:border-0">
      <span className="text-q-body">{hit.strategyName}</span>
      <div className="flex items-center gap-3">
        <span className="text-q-muted">红 {hit.redHitCount}/{hit.predictedReds.length}</span>
        <span className="text-q-muted">蓝 {hit.blueHitCount}/{hit.predictedBlues.length}</span>
        <span className="text-q-accent font-medium">总 {hit.totalHitCount}</span>
      </div>
    </div>
  );
}

export function ReviewDetailList({ details, loading, hasMore, onLoadMore }: Props) {
  const [expandedId, setExpandedId] = useState<number | null>(null);

  if (loading && (!details || details.length === 0)) {
    return <div className="bg-q-paper p-6 rounded shadow-sm animate-pulse mb-8"><div className="h-60 bg-q-border/20 rounded"></div></div>;
  }

  if (!details || details.length === 0) {
    return null;
  }

  return (
    <div className="bg-q-paper p-6 rounded shadow-sm border border-q-border/20 mb-8">
      <h3 className="text-q-heading font-semibold mb-4 text-sm tracking-wider">逐期复盘明细</h3>
      <div className="flex flex-col gap-3">
        {details.map((d) => {
          const isExpanded = expandedId === d.id;
          return (
            <div key={d.id} className="border border-q-border/20 rounded overflow-hidden">
              <div
                className="p-4 cursor-pointer hover:bg-q-base/30 transition-colors"
                onClick={() => setExpandedId(isExpanded ? null : d.id)}
              >
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-3">
                    <span className="text-q-dark font-medium">{d.drawDate}</span>
                    <span className="text-xs text-q-accent bg-q-accent/10 px-2 py-0.5 rounded">
                      {d.lotteryType === 'ssq' ? '双色球' : '大乐透'}
                    </span>
                    <span className="text-xs text-q-muted">{d.dunJu}局</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <HitBadge hits={d.totalRedHits} total={6} label="红" />
                    <HitBadge hits={d.totalBlueHits} total={1} label="蓝" />
                    {isExpanded ? <ChevronUp className="w-4 h-4 text-q-muted" /> : <ChevronDown className="w-4 h-4 text-q-muted" />}
                  </div>
                </div>
                <p className="text-xs text-q-body/70 leading-relaxed">{d.reviewSummary}</p>
              </div>
              {isExpanded && d.strategyHits && (
                <div className="px-4 pb-4 border-t border-q-border/15 bg-q-base/20">
                  <div className="pt-3">
                    {d.strategyHits.map((hit) => (
                    <div key={hit.group}>
                      <StrategyHitRow hit={hit} />
                    </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {hasMore && (
        <div className="mt-4 text-center">
          <button
            onClick={onLoadMore}
            disabled={loading}
            className="text-xs text-q-accent hover:text-q-heading transition-colors disabled:opacity-40"
          >
            {loading ? '加载中...' : '加载更多'}
          </button>
        </div>
      )}
    </div>
  );
}