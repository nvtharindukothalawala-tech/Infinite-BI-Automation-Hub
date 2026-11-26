import {
  ImportWorkspace,
} from "@/components/imports/import-workspace";

export const dynamic = "force-dynamic";

function getColomboDate(): string {

  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Colombo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const year = parts.find(
    (part) => part.type === "year"
  )?.value;

  const month = parts.find(
    (part) => part.type === "month"
  )?.value;

  const day = parts.find(
    (part) => part.type === "day"
  )?.value;

  return `${year}-${month}-${day}`;
}

export default function ImportsPage() {

  return (
    <ImportWorkspace
      initialDate={getColomboDate()}
    />
  );
}
