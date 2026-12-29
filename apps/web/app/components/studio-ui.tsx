import { BookOpen } from "lucide-react";

export function StudioEmpty({ si, children }: { si: boolean; children?: React.ReactNode }) {
  return <div className="studio-empty" role="status">{children ?? (si
    ? "මෙම පාඩම සඳහා පැහැදිලි අධ්‍යයන කරුණු තවම ලබාගත නොහැක. මුල් පෙළපොත බලන්න."
    : "Study material is unavailable for this lesson. Read the original textbook.")}</div>;
}

export function StudioSource({ page, si, onOpen }: { page?: number | null; si: boolean; onOpen: (page: number) => void }) {
  if (!page) return null;
  return <button className="secondary studio-source-link studio-no-print" type="button" onClick={() => onOpen(page)}>
    <BookOpen size={16} aria-hidden="true" /> {si ? "පෙළපොත් පිටුව" : "Textbook page"} {page}
  </button>;
}
