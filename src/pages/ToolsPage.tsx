import { ArrowDownToLine } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { tools, type FontTool } from "../data/tools";

const SITE_TITLE = "Ankit Bhandari";

/**
 * A font as a specimen: visitors type in it at any size before they take
 * the file.
 */
const FontCard = ({ font }: { font: FontTool }) => {
  const [text, setText] = useState(font.sample);
  const [size, setSize] = useState(40);
  const testerRef = useRef<HTMLTextAreaElement>(null);
  const testerId = useId();
  const sizeId = useId();

  // The tester grows with what's typed in it instead of scrolling.
  useLayoutEffect(() => {
    const el = testerRef.current;
    if (!el) return;
    const fit = () => {
      el.style.height = "auto";
      el.style.height = `${el.scrollHeight}px`;
    };
    fit();
    window.addEventListener("resize", fit);
    void document.fonts?.load(`${size}px "${font.family}"`).then(fit).catch(() => {});
    return () => window.removeEventListener("resize", fit);
  }, [text, size, font.family]);

  return (
    <article className="overflow-hidden rounded-xl border border-line bg-raise/45">
      <div className="px-5 pt-5">
        <h2 className="font-display text-[22px] leading-[1.2] font-medium text-ink">{font.name}</h2>
        <p className="mt-1 text-ink-2">{font.description}</p>
      </div>

      <label htmlFor={testerId} className="sr-only">
        Type to try {font.name}
      </label>
      <textarea
        id={testerId}
        ref={testerRef}
        rows={1}
        spellCheck={false}
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="tool-tester"
        style={{ fontFamily: `"${font.family}", var(--font-sans)`, fontSize: size }}
      />

      <div className="flex items-center gap-3 px-5 pb-4 text-[13px] text-ink-3">
        <label htmlFor={sizeId}>Size</label>
        <input
          id={sizeId}
          type="range"
          min={20}
          max={72}
          value={size}
          onChange={(e) => setSize(Number(e.target.value))}
          className="tool-size"
        />
        <span className="font-mono text-[12px] tabular-nums">{size}px</span>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-t border-line bg-paper px-5 py-3.5">
        <p className="font-mono text-[12px] text-ink-3">
          {font.format} · {font.size.toLowerCase()} · {font.characters} characters ·{" "}
          <a
            href={font.license.url}
            target="_blank"
            rel="noopener noreferrer"
            className="underline decoration-line underline-offset-4 transition-colors hover:text-accent"
          >
            {font.license.name.toLowerCase()}
          </a>
        </p>
        <a
          href={font.href}
          download
          className="pressable inline-flex items-center gap-2 rounded-lg bg-accent px-3.5 py-2 text-sm font-medium whitespace-nowrap text-paper hover:opacity-90"
        >
          <ArrowDownToLine size={15} />
          Download .{font.format}
        </a>
      </div>
      <p className="bg-paper px-5 pb-4 text-[13.5px] text-ink-2">{font.coverage}</p>
    </article>
  );
};

/** Small things I've made that anyone can use. */
const ToolsPage = () => {
  useEffect(() => {
    document.title = `Tools · ${SITE_TITLE}`;
    return () => {
      document.title = SITE_TITLE;
    };
  }, []);

  return (
    <div>
      <h1 className="font-display text-[40px] leading-[1.08] font-normal tracking-[-0.01em] text-ink">
        Tools
      </h1>
      <p className="mt-3 mb-10 text-ink-2">Small things I made that you&rsquo;re welcome to use.</p>
      <div className="flex flex-col gap-6">
        {tools.map((tool) => (
          <FontCard key={tool.name} font={tool} />
        ))}
      </div>
    </div>
  );
};

export default ToolsPage;
