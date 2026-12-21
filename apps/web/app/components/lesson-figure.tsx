import {useEffect,useState} from "react";
import {api} from "../lib/api";
export function LessonFigure({ path, label, unavailable }: { path: string; label: string; unavailable: string }) {
  const [url, setUrl] = useState<string>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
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
  }, [path]);
  if (failed) return <p>{unavailable}</p>;
  // A private, short-lived browser object URL cannot be optimized by Next.
  // eslint-disable-next-line @next/next/no-img-element
  return url ? <img src={url} alt={label} className="lesson-figure" /> : <progress aria-label={label} />;
}
