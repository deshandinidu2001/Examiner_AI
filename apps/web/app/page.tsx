export default function Home() {
  return (
    <main className="mx-auto grid min-h-dvh max-w-2xl content-center px-5 py-12 sm:px-8">
      <header className="rounded-t-lg bg-[#142942] px-6 py-10 text-white sm:px-10 sm:py-14">
        <h1 className="text-4xl font-bold tracking-tight sm:text-6xl">Examiner AI</h1>
        <p className="mt-3 text-base text-[#d3edec] sm:text-lg">
          Exam practice in Sinhala and English
        </p>
      </header>
      <p
        className="rounded-b-lg border border-t-0 border-[#cbdae5] bg-white px-6 py-7 text-lg leading-relaxed font-medium sm:px-10 sm:py-9 sm:text-xl"
        lang="si"
      >
        ශ්‍රී ලංකාවේ සිසුන් සඳහා විභාග පුහුණුව
      </p>
    </main>
  );
}
