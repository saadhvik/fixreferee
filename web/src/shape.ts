// Checks data as it arrives, and gives TypeScript its type from the same definition.
export type Shape<T> = (x: unknown, at: string) => T;
export type Of<S> = S extends Shape<infer T> ? T : never;

const fail = (at: string, want: string): never => {
  throw new Error(`${at} should be ${want}`);
};

export const text: Shape<string> = (x, at) => (typeof x === "string" ? x : fail(at, "text"));
export const whole: Shape<number> = (x, at) =>
  typeof x === "number" && Number.isInteger(x) ? x : fail(at, "a whole number");
export const number: Shape<number> = (x, at) =>
  typeof x === "number" && Number.isFinite(x) ? x : fail(at, "a number");
export const yesNo: Shape<boolean> = (x, at) => (typeof x === "boolean" ? x : fail(at, "true or false"));

export const oneOf =
  <const T extends string>(...allowed: T[]): Shape<T> =>
  (x, at) =>
    allowed.find((a) => a === x) ?? fail(at, allowed.join(" or "));

export const orNull =
  <T>(shape: Shape<T>): Shape<T | null> =>
  (x, at) =>
    x === null ? null : shape(x, at);

export const list =
  <T>(shape: Shape<T>): Shape<T[]> =>
  (x, at) =>
    Array.isArray(x) ? x.map((item, i) => shape(item, `${at}[${i}]`)) : fail(at, "a list");

// Keeps only the named fields, so nothing extra reaches a page by accident.
export const object =
  <S extends Record<string, Shape<unknown>>>(fields: S): Shape<{ [K in keyof S]: Of<S[K]> }> =>
  (x, at) => {
    if (typeof x !== "object" || x === null) return fail(at, "an object");
    const from = x as Record<string, unknown>;
    return Object.fromEntries(
      Object.entries(fields).map(([key, shape]) => [key, shape(from[key], `${at}.${key}`)]),
    ) as { [K in keyof S]: Of<S[K]> };
  };
