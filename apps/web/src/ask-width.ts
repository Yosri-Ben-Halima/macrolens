export const ASK_MIN = 300;
export const ASK_MAX = 720;
/** Keeps Ask between 300px and 720px, and never wider than 55% of the window, so the charts keep room. */
export const clampAskWidth = (width: number) => Math.round(Math.min(Math.max(width, ASK_MIN), Math.min(ASK_MAX, window.innerWidth * 0.55)));
