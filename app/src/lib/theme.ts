import { StyleSheet } from "react-native";

export const colors = {
  bg: "#f5f6f8", card: "#ffffff", ink: "#1a1f2b", muted: "#6b7280", line: "#e3e6eb",
  primary: "#3b5bdb", danger: "#d6336c", navy: "#151c2c",
};

export const ui = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  card: { backgroundColor: colors.card, borderRadius: 14, borderWidth: 1, borderColor: colors.line, overflow: "hidden" },
  panel: { backgroundColor: colors.card, borderRadius: 14, borderWidth: 1, borderColor: colors.line, padding: 18 },
  h1: { fontSize: 24, fontWeight: "800", color: colors.ink },
  h2: { fontSize: 18, fontWeight: "700", color: colors.ink },
  body: { fontSize: 16, lineHeight: 25, color: colors.ink },
  muted: { fontSize: 14, color: colors.muted },
  error: { fontSize: 14, color: colors.danger, marginTop: 6 },
  label: { fontSize: 15, fontWeight: "700", color: colors.ink, marginBottom: 6 },
  hint: { fontSize: 13, color: colors.muted, marginTop: 4 },
  input: {
    borderWidth: 1, borderColor: "#d5dae2", borderRadius: 10, paddingHorizontal: 14, paddingVertical: 11,
    fontSize: 16, color: colors.ink, backgroundColor: "#fff",
  },
  btn: {
    borderRadius: 10, borderWidth: 1, borderColor: colors.line, backgroundColor: colors.card,
    paddingHorizontal: 16, paddingVertical: 10, alignItems: "center", justifyContent: "center",
  },
  btnPrimary: { backgroundColor: colors.primary, borderColor: colors.primary },
  btnText: { fontSize: 15, color: colors.ink, fontWeight: "600" },
  btnTextPrimary: { color: "#fff" },
  link: { fontSize: 15, color: colors.primary, fontWeight: "700" },
});
