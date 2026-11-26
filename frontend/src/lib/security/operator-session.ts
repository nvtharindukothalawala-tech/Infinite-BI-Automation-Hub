import "server-only";

import {
  createHmac,
  randomBytes,
  timingSafeEqual,
} from "node:crypto";

export const COOKIE_NAME = "infinite_operator_session";

export const SESSION_SECONDS = 8 * 60 * 60;

function secret(): string {

  const key = process.env.INFINITE_OPERATOR_SESSION_SECRET;

  if (!key || key.length < 32) {
    throw new Error("Operator session configuration unavailable.");
  }

  return key;
}

export function safeEqual(a: string, b: string): boolean {

  const left = Buffer.from(a);
  const right = Buffer.from(b);

  return left.length === right.length &&
    timingSafeEqual(left, right);
}

function sign(payload: string): string {

  return createHmac("sha256", secret())
    .update(payload)
    .digest("hex");
}

export function createOperatorSession(): string {

  const expires = Math.floor(Date.now() / 1000)
    + SESSION_SECONDS;

  const nonce = randomBytes(24).toString("hex");

  const payload = `${expires}.${nonce}`;

  return `${payload}.${sign(payload)}`;
}

export function verifyOperatorSession(
  token: string | undefined,
): boolean {

  if (!token || token.length > 256) return false;

  try {

    const parts = token.split(".");

    if (parts.length !== 3) return false;

    const [expires, nonce, signature] = parts;

    if (!/^\d+$/.test(expires)) return false;

    if (!/^[a-f0-9]{48}$/.test(nonce)) return false;

    if (!/^[a-f0-9]{64}$/.test(signature)) return false;

    const now = Math.floor(Date.now() / 1000);

    const expiration = Number(expires);

    if (
      !Number.isSafeInteger(expiration) ||
      expiration <= now ||
      expiration > now + SESSION_SECONDS
    ) return false;

    return safeEqual(
      signature,
      sign(`${expires}.${nonce}`),
    );

  } catch {

    return false;
  }
}
