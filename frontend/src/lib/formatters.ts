const currencyFormatter = new Intl.NumberFormat(
  "en-LK",
  {
    style: "currency",
    currency: "LKR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  },
);

export function formatLKR(cents: number): string {
  if (!Number.isSafeInteger(cents)) {
    return "Unavailable";
  }

  return currencyFormatter.format(cents / 100);
}

export function formatReportDate(value: string): string {
  const date = new Date(`${value}T00:00:00+05:30`);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Colombo",
  }).format(date);
}

export function formatLocalTimestamp(
  value: string | null,
): string {
  if (!value) {
    return "Unknown";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "medium",
    timeZone: "Asia/Colombo",
  }).format(date);
}
