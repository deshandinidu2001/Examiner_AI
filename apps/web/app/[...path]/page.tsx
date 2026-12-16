import { notFound, redirect } from "next/navigation";
import { Workspace } from "../components/workspace";
import { destination } from "../lib/navigation";

export default async function WorkspacePage({ params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  if (path.length===1 && ["study","library","progress","dashboard","mcqs","papers"].includes(path[0])) redirect("/");
  if (!destination("/" + path.join("/"))) notFound();
  return <Workspace />;
}
