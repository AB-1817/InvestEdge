import { useEffect, useId, useRef, type ReactNode } from "react";
import css from "./dialog.module.css";

/** A modal built on the native element: focus stays inside it, Esc closes it, and focus returns to the opener. */
export default function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    const opener = document.activeElement;
    if (d && !d.open) d.showModal();
    return () => {
      d?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog ref={ref} className={css.dialog} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }} onClick={(e) => { if (e.target === ref.current) onClose(); }}>
      <div className={css.body}>
        <h2 id={id} className={css.title}>{title}</h2>
        {children}
      </div>
    </dialog>
  );
}

export function ConfirmDialog({ title, body, confirm, busy, error, onConfirm, onClose }: {
  title: string; body: ReactNode; confirm: string; busy?: boolean; error?: string | null; onConfirm: () => void; onClose: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <p className={css.text}>{body}</p>
      {error && <p role="alert" className={css.error}>{error}</p>}
      <div className={css.actions}>
        <button type="button" className="btn btn-secondary" onClick={onClose} autoFocus>Cancel</button>
        <button type="button" className={`btn ${css.danger}`} onClick={onConfirm} disabled={busy}>{busy ? "Working…" : confirm}</button>
      </div>
    </Dialog>
  );
}
