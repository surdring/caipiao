import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend
} from 'recharts';
import { TrendPoint } from '../types';
import { useState, useEffect } from 'react';

const STRATEGY_COLORS = [
  '#C48D3C',
  '#7A623A',
  '#B8A88A',
  '#5C4724',
  '#D4A943',
];

const STRATEGY_LABELS: Record<number, string> = {
  1: '策略1',
  2: '策略2',
  3: '策略3',
  4: '策略4',
  5: '策略5',
};

interface StrategyTrendChartProps {
  data: TrendPoint[];
  loading?: boolean;
}

export function StrategyTrendChart({ data, loading }: StrategyTrendChartProps) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setMounted(true), 50);
    return () => clearTimeout(timer);
  }, []);

  if (loading) {
    return (
      <div className="w-full h-64 animate-pulse">
        <div className="w-full h-full bg-q-border/20 rounded" />
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <div className="w-full h-64 flex items-center justify-center text-q-muted text-sm">
        暂无趋势数据
      </div>
    );
  }

  if (!mounted) {
    return (
      <div className="w-full h-64 flex items-center justify-center text-q-muted text-sm">
        加载中...
      </div>
    );
  }

  const chartData = data.map((p) => {
    const point: Record<string, string | number> = {
      date: p.drawDate.slice(5),
    };
    for (let g = 1; g <= 5; g++) {
      point[`strategy${g}`] = p.values[g] ?? 0;
    }
    return point;
  });

  return (
    <div className="w-full h-64" style={{ minHeight: '256px', minWidth: '100%' }}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
        <LineChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(211, 195, 168, 0.15)" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: '#7A623A' }}
            tickLine={false}
            axisLine={{ stroke: 'rgba(211, 195, 168, 0.3)' }}
            interval="preserveStartEnd"
          />
          <YAxis
            tick={{ fontSize: 10, fill: '#7A623A' }}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
            domain={[0, 'auto']}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#FCFAF2',
              border: '1px solid rgba(211, 195, 168, 0.3)',
              borderRadius: '4px',
              fontSize: '12px',
              fontFamily: '"Noto Serif SC", serif',
              color: '#7A623A',
            }}
          />
          <Legend
            wrapperStyle={{ fontSize: '11px', color: '#7A623A' }}
            iconType="plainline"
          />
          {[1, 2, 3, 4, 5].map((g, i) => (
            <Line
              key={g}
              type="monotone"
              dataKey={`strategy${g}`}
              name={STRATEGY_LABELS[g]}
              stroke={STRATEGY_COLORS[i]}
              strokeWidth={g === 5 ? 2 : 1}
              dot={false}
              activeDot={{ r: 3, strokeWidth: 0 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}