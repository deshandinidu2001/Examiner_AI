function History() {
  return <>
    <path d="M18 131h270M31 135h93m9 0h71m8 0h59M55 139h96m6 0h70" />
    <path d="M23 130q-5-12 5-11-3-10 6-8-2-11 8-7 6-13 13-2 10-1 7 11 11-3 14 12M218 115q1-11 11-8-2-17 10-13 4-13 13-1 8-8 13 6 13-5 11 10 12-1 6 14" />
    <path d="M36 129l11-15m-1 15 9-11m191 8 14-22m-5 24 12-17m-3 17 8-10" />
    <path d="M69 112c2-33 29-58 64-65h34c36 6 62 35 64 65Z" fill="var(--sky)" />
    {Array.from({length: 15}, (_, i) =>
      <path key={i} d={`M${168 + i * 3} ${53 + i * 3.3}q${42 - i*2.7} ${16 - i} ${42 - i*2.5} ${56 - i*3.3}`} opacity=".56" strokeWidth=".8" />)}
    <path d="M76 105q7-35 44-50M65 112h170v5H65zM60 117h180v6H60zM52 123h196v7H52Z" />
    <path d="M131 47V33h38v14M128 33h44v-3h-44zM142 30l6-21h4l6 21m-8-21V4m-4 12h8m-10 5h12m-14 5h16M136 36v8m5-8v8m5-8v8m5-8v8m5-8v8m5-8v8m4-8v8" />
    <path d="M104 127h92m-127-7h34m95 0h34M61 126h33m108 0h39M63 53l9 2 5-5m8-10 7 3 8-4m118 2 8 4 7-5" />
  </>;
}

function Science() {
  return <g transform="rotate(-19 150 75)">
    <ellipse cx="150" cy="75" rx="132" ry="42" strokeDasharray="2 5"/>
    <circle cx="150" cy="75" r="55" fill="var(--sky)" />
    <path d="M111 37q43 19 84 6m-90 1q45 20 94 7M99 55q47 22 104 8M96 62q61 25 108 10M102 96q40 17 94 8m-88 6q31 14 82 2" />
    {Array.from({length: 12}, (_, i) =>
      <path key={i} d={`M${168+i*2.7} ${26+i*3}q${43-i*3} ${46-i*2} ${-1+i} ${98-i*5}`} opacity=".52" strokeWidth=".85"/>)}
    <path d="M98 57C-21 68 27 99 150 99s171-31 52-42l2 9c60 6 44 19-54 19S36 72 96 66Z" fill="var(--sky)" />
    <path d="M96 61C5 70 45 93 150 93s145-23 54-32M44 77q18 11 65 11m80 0q49-1 62-11" />
    <circle cx="59" cy="44" r="6" fill="var(--sky)" />
    <circle cx="220" cy="111" r="4" fill="currentColor" />
    <path d="M76 22v12m-6-6h12m148 98v10m-5-5h10M30 87v6m-3-3h6" />
  </g>;
}

function StudyBooks() {
  return <>
    <path d="M38 103l98 18 123-29v12l-123 30-98-18zM135 121v13M47 109l80 15m14 3 100-24" />
    <path d="M38 103l21-5m175-11 25 5M52 82v14l108 19 84-23V79l-84 21zm108 18v15M60 89l92 17m16 0 64-21" />
    <path d="M52 82l90-24 102 21M141 74Q96 37 54 47l33 28 73 17 60-34-25-30q-50 8-54 46l19 18M70 52q25-3 58 20m25-12q11-17 39-24m-34 30q9-16 38-22" fill="var(--sky)"/>
    <path d="M86 77l-5 24 10-4 7 6 4-22M43 39v-9m-5 5h10m168-14v10m-5-5h10m6 24 14-6" />
  </>;
}

export function SubjectSketch({ slug }: { slug: string }) {
  return <svg aria-hidden="true" viewBox="0 0 300 150" fill="none" stroke="currentColor"
    strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
    {slug === "history" ? <History /> : slug === "science" ? <Science /> : <StudyBooks />}
  </svg>;
}
