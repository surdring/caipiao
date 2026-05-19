import { useState, useEffect, useCallback } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from 'recharts';
import { motion } from 'framer-motion';
import { AlertCircle, RefreshCw } from 'lucide-react';

export function HistoryChart() {
  const [data, setData] = useState<{ number: string; frequency: number }[]>([]);
  const [lotteryType, setLotteryType] = useState('ssq');
  const [range, setRange] = useState('30');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mounted, setMounted] = useState(false);

  const loadData = useCallback(() => {
    setLoading(true);
    setError(null);
    fetch(`/api/history?type=${lotteryType}&range=${range}`)
      .then(res => {
        if (!res.ok) return res.json().then(body => { throw new Error(body.message || body.error || body.detail || `请求失败 (${res.status})`); });
        return res.json();
      })
      .then(res => {
        setData(res);
        setLoading(false);
      })
      .catch(err => {
        setError(err.message || '数据加载失败');
        setLoading(false);
      });
  }, [lotteryType, range]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const timer = setTimeout(() => setMounted(true), 50);
    return () => clearTimeout(timer);
  }, []);

  return (
    <motion.div 
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="w-full bg-q-paper p-8 relative rounded overflow-hidden"
    >
      <div className="absolute left-0 top-0 bottom-0 w-px bg-q-accent opacity-50" />
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center mb-8 border-b border-q-border pb-4 pl-4">
        <h3 className="text-xl text-q-heading mb-4 sm:mb-0">历史出号频次</h3>
        <div className="flex items-center gap-4 text-sm text-q-muted">
          <select 
            value={lotteryType} 
            onChange={e => setLotteryType(e.target.value)}
            className="bg-transparent border-none outline-none focus:text-q-heading cursor-pointer hover:text-q-dark transition-colors"
          >
            <option value="ssq">双色球红球</option>
            <option value="lotto">大乐透前区</option>
          </select>
          <div className="w-px h-4 bg-q-border" />
          <select 
            value={range} 
            onChange={e => setRange(e.target.value)}
            className="bg-transparent border-none outline-none focus:text-q-heading cursor-pointer hover:text-q-dark transition-colors"
          >
            <option value="30">近 30 期</option>
            <option value="50">近 50 期</option>
            <option value="100">近 100 期</option>
          </select>
        </div>
      </div>

      <div className="w-full h-80 pl-2" style={{ minHeight: '320px', minWidth: '100%' }}>
        {error ? (
          <div className="w-full h-full flex flex-col items-center justify-center gap-4">
            <AlertCircle className="w-8 h-8 text-q-accent opacity-60" />
            <div className="text-center space-y-1">
              <p className="text-q-heading text-sm tracking-wide">星盘数据暂不可见</p>
              <p className="text-q-muted text-xs tracking-wider">天象流转，数据尚需片刻汇聚。请稍后重试。</p>
            </div>
            <button
              onClick={loadData}
              className="flex items-center gap-2 px-4 py-2 text-xs tracking-wider border border-q-accent/30 rounded text-q-accent hover:bg-q-accent/5 transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              重新读取
            </button>
          </div>
        ) : loading ? (
          <div className="w-full h-full flex flex-col justify-end px-2 pb-6">
            <div className="flex items-end justify-between gap-1 h-full">
              {[40, 65, 30, 80, 55, 45, 70, 35, 60, 50, 75, 40, 55, 85, 45, 60, 35, 70, 50, 65].map((h, i) => (
                <div
                  key={i}
                  className="flex-1 rounded-t-sm animate-pulse"
                  style={{ height: `${h}%`, backgroundColor: 'var(--color-q-border)' }}
                />
              ))}
            </div>
            <div className="w-full h-px mt-2" style={{ backgroundColor: 'var(--color-q-border)' }} />
          </div>
        ) : !mounted ? (
          <div className="w-full h-full flex items-center justify-center text-q-muted text-sm">
            加载中...
          </div>
        ) : data.length === 0 ? (
          <div className="w-full h-full flex items-center justify-center text-q-muted text-sm">
            暂无历史数据
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
            <BarChart data={data} margin={{ top: 10, right: 10, left: -25, bottom: 0 }}>
              <CartesianGrid strokeDasharray="2 2" vertical={false} stroke="var(--color-q-border)" />
              <XAxis dataKey="number" tick={{ fill: 'var(--color-q-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: 'var(--color-q-muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip 
                 cursor={{ fill: 'var(--color-q-accent)', opacity: 0.05 }}
                 contentStyle={{ backgroundColor: 'var(--color-q-paper)', borderColor: 'var(--color-q-border)', color: 'var(--color-q-heading)', borderRadius: '4px' }}
                 labelStyle={{ color: 'var(--color-q-dark)', marginBottom: '4px', fontWeight: 'bold' }}
              />
              <Bar dataKey="frequency" radius={[2, 2, 0, 0]} maxBarSize={30}>
                {data.map((entry, index) => (
                   <Cell key={`cell-${index}`} fill={entry.frequency > parseInt(range, 10)/5 ? 'var(--color-q-accent)' : 'var(--color-q-muted)'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
      <p className="mt-8 text-xs text-q-muted max-w-2xl text-center md:text-left mx-auto md:mx-0 tracking-widest px-4">
         数据反映该时间段内开奖号码的事实出现频次，作为“Z-Score异常偏高策略”的对照参考验证底座。
      </p>
    </motion.div>
  );
}