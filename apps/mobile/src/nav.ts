import { createContext, useContext } from "react";

export type Route =
  | { name: "match"; id: number } | { name: "more" } | { name: "alerts" } | { name: "coach" } | { name: "friends" } | { name: "teams" } | { name: "team"; id: number }
  | { name: "tournaments" } | { name: "tournament"; id: number } | { name: "settings" } | { name: "support" } | { name: "ticket"; id: number } | { name: "pro" };

export const Nav = createContext<{ push: (r: Route) => void; back: () => void } | null>(null);
export const useNav = () => useContext(Nav)!;
