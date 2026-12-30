/** One family of springs, so everything on the site moves like the same material. */
export const spring = { type: "spring", stiffness: 380, damping: 32, mass: 0.8 } as const;
export const soft = { type: "spring", stiffness: 170, damping: 26, mass: 1 } as const;
export const stamp = { type: "spring", stiffness: 620, damping: 22, mass: 0.9 } as const;
