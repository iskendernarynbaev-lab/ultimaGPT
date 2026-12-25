import type { ReactNode } from "react";
import { Aurora } from "./Aurora";
import { LanguageSwitch } from "./LanguageSwitch";
import { Logo } from "./Logo";

interface Props {
  title: string;
  lead: string;
  children: ReactNode;
}

/** Общий вид страниц входа. */
export function AuthStage({ title, lead, children }: Props) {
  return (
    <main className="stage">
      <Aurora />
      <header className="stage-header">
        <Logo />
        <LanguageSwitch />
      </header>
      <section className="auth">
        <h1>{title}</h1>
        <p className="lead">{lead}</p>
        {children}
      </section>
    </main>
  );
}
