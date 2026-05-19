import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface Props {
  report: string | null;
  loading: boolean;
}

export function AIReviewReport({ report, loading }: Props) {
  if (loading) {
    return <div className="bg-q-paper p-6 rounded shadow-sm animate-pulse"><div className="h-60 bg-q-border/20 rounded"></div></div>;
  }

  if (!report) {
    return null;
  }

  return (
    <div className="bg-q-paper p-6 md:p-8 rounded shadow-sm border border-q-border/20">
      <div className="ai-report-content">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
        >
          {report}
        </ReactMarkdown>
      </div>
    </div>
  );
}