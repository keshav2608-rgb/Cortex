import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { useEffect, useRef } from "react";
import { X } from "lucide-react";
const variants = cva("btn", {
  variants: {
    variant: { default: "primary", outline: "outline-btn", ghost: "ghost" },
  },
});
export function Button({
  asChild,
  variant = "default",
  className = "",
  ...props
}: React.ComponentProps<"button"> & {
  asChild?: boolean;
  variant?: "default" | "outline" | "ghost";
}) {
  const Tag = asChild ? Slot : "button";
  return <Tag className={variants({ variant, className })} {...props} />;
}
export function Feedback({
  error,
  busy,
}: {
  error?: Error | null;
  busy?: boolean;
}) {
  return error ? (
    <p role="alert">{error.message}</p>
  ) : busy ? (
    <p role="status">Loading…</p>
  ) : null;
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={close}>
      <header>
        <h2>{title}</h2>
        <Button variant="ghost" onClick={close} aria-label="Close">
          <X />
        </Button>
      </header>
      {children}
    </dialog>
  );
}
