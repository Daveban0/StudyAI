import { Components } from 'react-markdown';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneLight, oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { useThemeStore } from '../store/themeStore';
import 'katex/dist/katex.min.css';

interface Props {
  content: string;
}

/**
 * Безопасный рендеринг Markdown ответов ИИ:
 * — санитизация (React-компоненты, raw HTML не рендерится);
 * — математические формулы KaTeX;
 * — подсветка синтаксиса кода.
 */
export default function MarkdownView({ content }: Props) {
  const theme = useThemeStore((s) => s.theme);

  const components: Components = {
    code({ className, children, ...props }) {
      const match = /language-(\w+)/.exec(className || '');
      const text = String(children).replace(/\n$/, '');
      if (match || text.includes('\n')) {
        return (
          <SyntaxHighlighter
            style={theme === 'dark' ? oneDark : oneLight}
            language={match?.[1] || 'text'}
            PreTag="div"
            customStyle={{ borderRadius: '0.5rem', fontSize: '0.875rem' }}
          >
            {text}
          </SyntaxHighlighter>
        );
      }
      return (
        <code className={className} {...props}>
          {children}
        </code>
      );
    },
    table({ children }) {
      return (
        <div className="overflow-x-auto">
          <table className="min-w-full border-collapse text-sm">{children}</table>
        </div>
      );
    },
  };

  return (
    <div className="prose-chat">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false, strict: false }]]}
        components={components}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
