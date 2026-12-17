import { randomUUID } from "expo-crypto";
import { Directory } from "expo-file-system";
import { useLayoutEffect, useRef, useState } from "react";
import { Platform, Text, View } from "react-native";
import { Button, s, useApp } from "../ui";
import { saveAccountExport, writeExport } from "./saveAccountExport";
import { exportCopy } from "./exportCopy";

function saveInBrowser(name: string, data: string) {
  const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  try {
    link.click();
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

async function pickDestination() {
  if (Platform.OS === "web") return (data: string) => saveInBrowser("demolens-export.json", data);
  const name = `demolens-export-${randomUUID()}.json`;
  const directory = await Directory.pickDirectoryAsync();
  return (data: string) => writeExport(directory, name, data);
}

export function AccountExport() {
  const { api, me, lang } = useApp();
  const token = api.token;
  const accountId = me.id;
  const text = exportCopy[lang];
  const running = useRef<AbortController | null>(null);
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "error" | "cancelled">("idle");

  useLayoutEffect(() => {
    setStatus("idle");
    return () => {
      running.current?.abort();
      running.current = null;
    };
  }, [api, accountId, token]);

  async function save() {
    if (running.current || !api.isCurrentToken(token)) return;
    const controller = new AbortController();
    running.current = controller;
    setStatus("saving");
    const result = await saveAccountExport({
      api,
      accountId,
      signal: controller.signal,
      isCurrent: () => running.current === controller,
      pickDestination,
    });
    if (running.current === controller) {
      running.current = null;
      setStatus(result);
    }
  }

  return (
    <View style={s.card}>
      <Text style={s.bold}>{text.title}</Text>
      <Text style={s.muted}>{text.help}</Text>
      <Button disabled={status === "saving"} title={text.save} onPress={() => void save()} />
      {status === "saving" && <Button quiet title={text.cancel} onPress={() => running.current?.abort()} />}
      {status !== "idle" && <Text accessibilityLiveRegion="polite" style={s.muted}>{text[status === "saved" && Platform.OS === "web" ? "started" : status]}</Text>}
    </View>
  );
}
