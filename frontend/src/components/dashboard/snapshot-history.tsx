import {
  formatLocalTimestamp,
} from "@/lib/formatters";

type SnapshotRow = {
  run_id: number;
  loaded_at_utc: string;
  sales_row_count: number;
  returns_row_count: number;
};

function SnapshotBars({
  records,
  field,
  title,
  color,
}: {
  records: SnapshotRow[];
  field: "sales_row_count" | "returns_row_count";
  title: string;
  color: string;
}) {

  const maximum = Math.max(
    1,
    ...records.map((record) => record[field]),
  );

  return (
    <div className="space-y-3">

      <h3 className="text-sm font-semibold text-slate-700">
        {title}
      </h3>

      {records.map((record) => (

        <div
          key={record.run_id}
          className="space-y-1"
        >

          <div className="flex justify-between gap-3 text-xs">

            <span className="text-slate-600">
              Run {record.run_id}
            </span>

            <strong className="tabular-nums">
              {record[field].toLocaleString("en-US")}
            </strong>

          </div>

          <div className="h-5 overflow-hidden rounded-md bg-slate-100">

            <div
              className={`h-full rounded-md ${color}`}
              style={{
                width: `${record[field] / maximum * 100}%`,
              }}
            />

          </div>

        </div>

      ))}

    </div>
  );
}

export function SnapshotHistory({
  records,
}: {
  records: SnapshotRow[];
}) {

  const sorted = [...records].sort(
    (a, b) => a.run_id - b.run_id,
  );

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

      <h2 className="font-semibold text-slate-900">
        Database Snapshot History
      </h2>

      <p className="mt-1 text-xs text-slate-500">
        Compare the recorded size of individual
        database snapshots.
      </p>

      {sorted.length === 0 ? (

        <p className="py-10 text-center text-sm text-slate-500">
          No database snapshots available.
        </p>

      ) : (

        <>

          <div className="mt-6 grid gap-8 md:grid-cols-2">

            <SnapshotBars
              records={sorted}
              field="sales_row_count"
              title="Sales Records"
              color="bg-blue-600"
            />

            <SnapshotBars
              records={sorted}
              field="returns_row_count"
              title="Return Records"
              color="bg-teal-600"
            />

          </div>

          <div className="mt-6 overflow-x-auto">

            <table className="w-full min-w-[600px] text-sm">

              <thead>

                <tr className="border-b border-slate-200 text-xs text-slate-500">

                  {[
                    "Snapshot",
                    "Loaded (Sri Lanka Time)",
                    "Sales Records",
                    "Return Records",
                  ].map((label) => (

                    <th
                      key={label}
                      scope="col"
                      className="px-3 py-3 text-left"
                    >
                      {label}
                    </th>

                  ))}

                </tr>

              </thead>

              <tbody>

                {[...sorted].reverse().map((record) => (

                  <tr
                    key={record.run_id}
                    className="border-b border-slate-100"
                  >

                    <td className="px-3 py-4 font-medium">
                      Run {record.run_id}
                    </td>

                    <td className="px-3 py-4 text-xs">
                      {formatLocalTimestamp(
                        record.loaded_at_utc
                      )}
                    </td>

                    <td className="px-3 py-4 tabular-nums">
                      {record.sales_row_count.toLocaleString("en-US")}
                    </td>

                    <td className="px-3 py-4 tabular-nums">
                      {record.returns_row_count.toLocaleString("en-US")}
                    </td>

                  </tr>

                ))}

              </tbody>

            </table>

          </div>

        </>

      )}

      <p className="mt-5 text-xs leading-relaxed text-slate-500">
        Snapshots may contain overlapping transactions.
        Record counts must not be summed across snapshots.
        Changes in dataset size do not establish business growth
        or source completeness.
      </p>

    </section>
  );
}
