export const symbolPath = "M1 34 18 3h8L9 34Zm12 0L28 7l4 8-10 19Zm13 0 8-15 8 15Z";

export function Mark() {
  return <svg viewBox="0 0 43 38" width="34" height="30" aria-hidden="true" fill="currentColor">
    <path d={symbolPath}/>
  </svg>;
}