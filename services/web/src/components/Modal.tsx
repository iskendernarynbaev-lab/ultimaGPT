import { type ReactNode, useId, useLayoutEffect, useRef } from "react";

interface Props {
  title: string;
  className: string;
  onClose: () => void;
  children: ReactNode;
}

export function Modal({ title, className, onClose, children }: Props) {
  const heading = useId();
  const dialog = useRef<HTMLDialogElement>(null);

  // showModal, а не open: браузер сам удержит фокус внутри окна. Закрываем до
  // удаления со страницы, тогда фокус вернётся на кнопку, открывшую окно.
  useLayoutEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      className={className}
      aria-labelledby={heading}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <h2 id={heading}>{title}</h2>
      {children}
    </dialog>
  );
}
