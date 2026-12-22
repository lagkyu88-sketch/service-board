import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { colors } from "@/lib/theme";

export default function RootLayout() {
  return (
    <>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.card },
          headerTitleStyle: { fontWeight: "800", color: colors.ink },
          headerTintColor: colors.ink,
          contentStyle: { backgroundColor: colors.bg },
        }}
      >
        <Stack.Screen name="index" options={{ title: "서비스 쇼케이스" }} />
        <Stack.Screen name="posts/new" options={{ title: "서비스 등록" }} />
        <Stack.Screen name="posts/[id]/index" options={{ title: "" }} />
        <Stack.Screen name="posts/[id]/edit" options={{ title: "서비스 수정" }} />
      </Stack>
    </>
  );
}
