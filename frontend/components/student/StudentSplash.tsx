export function StudentSplash({
  label = 'Food you 🧡, on time.',
}: Readonly<{ label?: string }>) {
  return (
    <div aria-label={label} className="space-y-4" role="status">
      <div className="grid min-h-64 place-items-center overflow-hidden rounded-3xl bg-swiggy-orange px-6 py-10 text-center text-white">
        <div>
          <span
            aria-hidden="true"
            className="mx-auto mb-4 grid size-14 place-items-center rounded-2xl bg-white/15 text-3xl"
          >
            🧡
          </span>
          <p className="text-lg font-extrabold">{label}</p>
          <span className="mx-auto mt-5 block size-5 animate-spin rounded-full border-2 border-white/40 border-t-white" />
        </div>
      </div>
      <div aria-hidden="true" className="space-y-3">
        {[0, 1, 2].map((item) => (
          <div
            className="flex animate-pulse gap-3 rounded-2xl border border-swiggy-border bg-white p-3"
            key={item}
          >
            <span className="size-[72px] shrink-0 rounded-xl bg-swiggy-canvas" />
            <span className="flex min-w-0 flex-1 flex-col justify-center gap-2">
              <span className="h-3 w-3/4 rounded bg-swiggy-canvas" />
              <span className="h-3 w-1/2 rounded bg-swiggy-canvas" />
              <span className="h-3 w-1/3 rounded bg-swiggy-canvas" />
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
