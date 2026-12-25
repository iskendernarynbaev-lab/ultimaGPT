import { Check, Copy } from "lucide-react";
import { type ComponentProps, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import { useTexts } from "../i18n/language";

/** Текст модели недоверенный: HTML из него не выполняется, картинки не грузятся. */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{
          a: ({ node: _, ...props }) => (
            <a {...props} target="_blank" rel="noopener noreferrer" />
          ),
          // Адрес картинки мог бы унести данные из диалога на чужой сервер.
          img: ({ alt, src }) => (
            <code>{alt || (typeof src === "string" ? src : "")}</code>
          ),
          pre: ({ node: _, ...props }) => <CodeBlock {...props} />,
          table: ({ node: _, ...props }) => (
            <div className="table-scroll">
              <table {...props} />
            </div>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

function CodeBlock(props: ComponentProps<"pre">) {
  const t = useTexts();
  const block = useRef<HTMLPreElement>(null);
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(block.current?.textContent ?? "");
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="code-block">
      <button type="button" className="copy" onClick={copy}>
        {copied ? <Check size={14} /> : <Copy size={14} />}
        {copied ? t.chat.copied : t.chat.copy}
      </button>
      <pre ref={block} {...props} />
    </div>
  );
}
