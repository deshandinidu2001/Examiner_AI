import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Page } from "react-pdf";

const defaultRatio = 0.75;

export function PdfScroll({ stage, total, jump, width, height, zoom, fitWidth, onPage, loading, unavailable }: {
  stage: RefObject<HTMLDivElement | null>;
  total: number;
  jump: { page: number };
  width: number;
  height: number;
  zoom: number;
  fitWidth: boolean;
  onPage: (page: number) => void;
  loading: string;
  unavailable: string;
}) {
  const initialPage = Math.min(total, Math.max(1, jump.page));
  const list = useRef<HTMLDivElement>(null);
  const active = useRef(initialPage);
  const previousJump = useRef<typeof jump>(undefined);
  const measuredViewport = useRef({ width: 0, height: 0 });
  const [ratios, setRatios] = useState<Record<number, number>>({});
  const [nearby, setNearby] = useState(() => new Set([initialPage]));
  const pages = useMemo(() => Array.from({ length: total }, (_, index) => index + 1), [total]);

  useLayoutEffect(() => {
    const viewport = stage.current;
    const requested = previousJump.current !== jump;
    const page = requested ? Math.max(1, Math.min(total, jump.page)) : active.current;
    const frame = list.current?.children[page - 1];
    if (!viewport || !frame) return;
    measuredViewport.current = { width: viewport.clientWidth, height: viewport.clientHeight };
    const padding = parseFloat(getComputedStyle(viewport).paddingBlockStart);
    viewport.scrollTo({ top: viewport.scrollTop + frame.getBoundingClientRect().top - viewport.getBoundingClientRect().top - padding });
    active.current = page;
    previousJump.current = jump;
    const update = requestAnimationFrame(() => onPage(page));
    return () => cancelAnimationFrame(update);
  }, [fitWidth, height, jump, onPage, stage, total, width, zoom]);

  useEffect(() => {
    const viewport = stage.current;
    const frames = list.current?.children;
    if (!viewport || !frames) return;
    const observed = new Set<number>();
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const page = Number(entry.target.getAttribute("data-pdf-page"));
        if (entry.isIntersecting) observed.add(page);
        else observed.delete(page);
      }
      setNearby(new Set(observed));
    }, { root: viewport, rootMargin: "280px 0px" });
    for (const frame of Array.from(frames)) observer.observe(frame);

    let pending = 0;
    const trackPage = () => {
      if (pending) return;
      pending = requestAnimationFrame(() => {
        pending = 0;
        // Resizing can clamp scrollTop before the updated page geometry is applied.
        const { width, height } = measuredViewport.current;
        if (viewport.clientWidth !== width || viewport.clientHeight !== height) return;
        const edge = viewport.getBoundingClientRect().top + 16;
        let low = 0;
        let high = frames.length - 1;
        while (low < high) {
          const middle = Math.floor((low + high) / 2);
          if (frames[middle].getBoundingClientRect().bottom > edge) high = middle;
          else low = middle + 1;
        }
        active.current = low + 1;
        onPage(low + 1);
      });
    };
    viewport.addEventListener("scroll", trackPage, { passive: true });
    return () => {
      observer.disconnect();
      cancelAnimationFrame(pending);
      viewport.removeEventListener("scroll", trackPage);
    };
  }, [onPage, stage, total]);

  function dimensions(page: number) {
    const ratio = ratios[page] ?? defaultRatio;
    const pageWidth = Math.max(1, Math.floor(zoom * Math.min(width, fitWidth ? Infinity : height * ratio)));
    return { width: pageWidth, height: Math.ceil(pageWidth / ratio) };
  }

  return <div className="pdf-page-flow" ref={list}
    style={{ paddingBlockEnd: Math.max(0, height - dimensions(total).height) }}>
    {pages.map(page => {
      const size = dimensions(page);
      return <div key={page} data-pdf-page={page} className="pdf-flow-page" style={size}>
        {nearby.has(page) && <Page pageNumber={page} width={size.width} renderAnnotationLayer={false}
          renderTextLayer={false} loading={loading} error={unavailable}
          onLoadSuccess={source => {
            const { width, height } = source.getViewport({ scale: 1 });
            const ratio = width / height;
            setRatios(old => old[page] === ratio ? old : { ...old, [page]: ratio });
          }} />}
      </div>;
    })}
  </div>;
}
