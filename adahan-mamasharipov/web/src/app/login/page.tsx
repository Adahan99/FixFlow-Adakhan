import type { Metadata } from "next";
import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string; expired?: string }>;
}) {
  const { next, expired } = await searchParams;
  // Demo accounts are a development convenience only; they are never rendered in production.
  const showDemo = process.env.NODE_ENV !== "production";
  return <LoginForm next={next ?? ""} expired={expired === "1"} showDemo={showDemo} />;
}
