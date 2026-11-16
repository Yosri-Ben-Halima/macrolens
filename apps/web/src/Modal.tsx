import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

/** A centered modal dialog: Escape, the close button or a click on the backdrop closes it, and focus returns to its opener. */
export default function Modal({ title, subtitle, close, children, closeLabel = "Close" }: {
  title: string; subtitle?: ReactNode; close: () => void; children: ReactNode; closeLabel?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const headingId = useId();
  useEffect(() => {
    const dialog = ref.current;
    // The dialog unmounts rather than closing natively, so restore focus to its opener ourselves.
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (opener?.isConnected) opener.focus();
    };
  }, []);
  return <dialog ref={ref} className="inspector" aria-labelledby={headingId} onCancel={event => { event.preventDefault(); close(); }} onClick={event => { if (event.target === event.currentTarget) close(); }}>
    <div className="dialog-heading"><h2 id={headingId}>{title}</h2><button className="icon-button" onClick={close} aria-label={closeLabel}><X size={20} /></button></div>
    {subtitle && <p className="muted">{subtitle}</p>}
    {children}
  </dialog>;
}
