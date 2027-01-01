const globalViews = ["practice", "study-plan", "readiness", "classes", "subscription", "skills"] as const;
export const activities = ["study", "papers", "mcqs", "progress", "library", "lessons"] as const;

export type GlobalView = "subjects" | typeof globalViews[number];
export type Activity = typeof activities[number];
export type Destination =
  | { view: GlobalView; slug?: undefined }
  | { view: "subject" | Activity; slug: string };

export function destination(path: string): Destination | null {
  if (path === "/login" || path === "/register" || path === "/" || path === "/subjects") return { view: "subjects" };
  if (path === "/study-plan/daily" || path === "/study-plan/weekly") return { view: "study-plan" };
  const global = globalViews.find((view) => path === "/" + view);
  if (global) return { view: global };

  const note = /^\/subjects\/([a-z0-9]+(?:-[a-z0-9]+)*)\/lessons\/[1-9]\d*\/(?:short|medium|detailed)$/.exec(path);
  if (note && note[1].length <= 80) return { view: "lessons", slug: note[1] };
  const lesson = /^\/subjects\/([a-z0-9]+(?:-[a-z0-9]+)*)\/(lessons|study)\/[1-9]\d*$/.exec(path);
  if (lesson && lesson[1].length <= 80) return { view: lesson[2] as "lessons" | "study", slug: lesson[1] };
  const topic = /^\/subjects\/([a-z0-9]+(?:-[a-z0-9]+)*)\/mcqs\/(10|11)(?:\/[1-9]\d*(?:\/(?:past|model))?)?$/.exec(path);
  if(topic && topic[1].length<=80) return {view:"mcqs",slug:topic[1]};
  const paper = /^\/subjects\/([a-z0-9]+(?:-[a-z0-9]+)*)\/papers\/(mcq|essay|full)(?:\/(\d{4}))?$/.exec(path);
  if (paper && paper[1].length <= 80) return {view:"papers", slug:paper[1]};
  const match = /^\/subjects\/([a-z0-9]+(?:-[a-z0-9]+)*)(?:\/([a-z]+))?$/.exec(path);
  if (!match || match[1].length > 80) return null;
  const slug = match[1];
  if (!match[2]) return { view: "subject", slug };
  const activity = activities.find((view) => view === match[2]);
  return activity ? { view: activity, slug } : null;
}

export function subjectPath(slug: string, activity?: Activity) {
  const base = "/subjects/" + encodeURIComponent(slug);
  return activity ? base + "/" + activity : base;
}
