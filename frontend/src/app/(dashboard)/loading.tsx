export default function DashboardLoading() {

  return (
    <div
      role="status"
      aria-busy="true"
      className="space-y-6"
    >

      <span className="sr-only">
        Loading dashboard information.
      </span>

      <div
        aria-hidden="true"
        className="animate-pulse space-y-6"
      >

        <div className="space-y-3">

          <div className="h-7 w-48 max-w-full rounded-md bg-slate-300" />

          <div className="h-3 w-80 max-w-full rounded-md bg-slate-200" />

        </div>

        <div className="h-16 rounded-xl border border-slate-200 bg-white" />

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

          {Array.from({ length: 4 }, (_, index) => (

            <div
              key={index}
              className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
            >

              <div className="h-3 w-24 rounded bg-slate-200" />

              <div className="h-7 w-32 max-w-full rounded bg-slate-300" />

              <div className="h-3 w-full rounded bg-slate-100" />

            </div>

          ))}

        </div>

        <div className="grid gap-5 xl:grid-cols-2">

          {Array.from({ length: 2 }, (_, index) => (

            <div
              key={index}
              className="space-y-5 rounded-xl border border-slate-200 bg-white p-5"
            >

              <div className="h-5 w-40 max-w-full rounded bg-slate-200" />

              <div className="h-64 rounded-lg bg-slate-100" />

            </div>

          ))}

        </div>

      </div>

    </div>
  );
}
