import { StrategyStats } from '../types';

interface Props {
  stats: StrategyStats[];
  loading?: boolean;
}

export function StrategyCompareTable({ stats, loading }: Props) {
  if (loading) {
    return <div className="bg-q-paper p-6 rounded shadow-sm animate-pulse mb-8"><div className="h-40 bg-q-border/20 rounded"></div></div>;
  }

  if (!stats || stats.length === 0) {
    return null;
  }

  return (
    <div className="bg-q-paper p-6 rounded shadow-sm border border-q-border/20 mb-8">
      <h3 className="text-q-heading font-semibold mb-4 text-sm tracking-wider">策略表现对比</h3>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-q-border/40">
              <th className="text-left py-2 px-3 text-q-muted font-medium">排名</th>
              <th className="text-left py-2 px-3 text-q-muted font-medium">策略</th>
              <th className="text-right py-2 px-3 text-q-muted font-medium">总期数</th>
              <th className="text-right py-2 px-3 text-q-muted font-medium">红球均命中</th>
              <th className="text-right py-2 px-3 text-q-muted font-medium">蓝球均命中</th>
              <th className="text-right py-2 px-3 text-q-muted font-medium">总均命中</th>
            </tr>
          </thead>
          <tbody>
            {stats.map((s, i) => (
              <tr key={s.group} className="border-b border-q-border/15 hover:bg-q-base/40 transition-colors">
                <td className="py-2 px-3">
                  <span className={`inline-flex items-center justify-center w-5 h-5 rounded-full text-xs ${
                    i === 0 ? 'bg-q-accent/20 text-q-accent font-semibold' : 'text-q-muted'
                  }`}>{i + 1}</span>
                </td>
                <td className="py-2 px-3 text-q-dark font-medium">{s.strategyName}</td>
                <td className="py-2 px-3 text-right text-q-body">{s.totalPeriods}</td>
                <td className="py-2 px-3 text-right text-q-body">{s.avgRedHits}</td>
                <td className="py-2 px-3 text-right text-q-body">{s.avgBlueHits}</td>
                <td className="py-2 px-3 text-right text-q-accent font-semibold">{s.avgTotalHits}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}