import { redirect } from "next/navigation";

// The proxy already routes "/" by role; this is the fallback when it is bypassed.
export default function Home() {
  redirect("/login");
}
