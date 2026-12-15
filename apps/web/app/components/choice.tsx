import { ArrowUpRight } from "lucide-react";

const colors = ["apricot","sage","sky-blue","butter","sky-blue","accent-wash","accent-wash","apricot","sky-blue","sage","butter","sage","accent-wash","sage","butter","accent-wash"];

export function Sketch({ art }: {art:number}) {
  return <span className="sketch" aria-hidden="true" style={{backgroundPosition:
    (art % 4 * 100 / 3) + "% " + (Math.floor(art / 4) * 100 / 3) + "%"}} />;
}

export function Choice({ art, label, onClick }: {art:number; label:string; onClick:()=>void}) {
  return <button className="choice" style={{backgroundColor:"var(--"+colors[art]+")"}} onClick={onClick}>
    <Sketch art={art} />
    <span>{label}<ArrowUpRight size={21} aria-hidden="true" /></span>
  </button>;
}
