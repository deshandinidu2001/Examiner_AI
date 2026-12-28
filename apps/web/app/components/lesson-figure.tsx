import {useEffect,useRef,useState} from "react";
import {api} from "../lib/api";
export function LessonFigure({ path, label, unavailable, lazy = false, ratio }: {
  path: string; label: string; unavailable: string; lazy?: boolean; ratio?: number;
}) {
  const placeholder = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(!lazy);
  const [url, setUrl] = useState<string>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (visible || !placeholder.current) return;
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer.disconnect();
        setVisible(true);
      }
    }, { rootMargin: "320px" });
    observer.observe(placeholder.current);
    return () => observer.disconnect();
  }, [visible]);
  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    api(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [path, visible]);
  if (failed) return <p>{unavailable}</p>;
  if (!url && lazy) return <div className="notes-figure-placeholder" ref={placeholder}
    style={{ aspectRatio: ratio && Math.min(5, Math.max(0.65, ratio)) }}>
    {visible && <progress aria-label={label} />}
  </div>;
  // A private, short-lived browser object URL cannot be optimized by Next.
  // eslint-disable-next-line @next/next/no-img-element
  return url ? <img src={url} alt={label} className="lesson-figure" /> : <progress aria-label={label} />;
}
