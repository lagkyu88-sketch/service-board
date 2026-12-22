import { useEffect, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, Text, TextInput, View } from "react-native";
import { router } from "expo-router";
import Button from "@/components/Button";
import { api, POST_FIELDS, type PostFields } from "@/lib/api";
import { colors, ui } from "@/lib/theme";

const EMPTY: PostFields = { title: "", author: "", deploy_url: "", github_url: "", demo_url: "", description: "" };

/** 서비스 등록과 수정 화면이 함께 쓰는 입력 양식 (6개 필수 항목 + 비밀번호) */
export default function PostForm({ editId }: { editId?: string }) {
  const [values, setValues] = useState<PostFields | null>(editId ? null : EMPTY);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!editId) return;
    api.getPost(editId, false)
      .then((p) => setValues({ title: p.title, author: p.author, deploy_url: p.deploy_url, github_url: p.github_url,
        demo_url: p.demo_url, description: p.description }))
      .catch((e) => setError(e.message));
  }, [editId]);

  if (!values) return error ? <Text style={[ui.error, { padding: 16 }]}>{error}</Text> : <ActivityIndicator style={{ marginTop: 40 }} color={colors.primary} />;

  async function submit() {
    const missing = POST_FIELDS.filter((f) => !values![f.key].trim()).map((f) => f.label);
    if (!values!.description.trim()) missing.push("설명");
    if (missing.length) { setError(`필수 항목을 채워 주세요: ${missing.join(", ")}`); return; }
    if (password.length < 4) { setError("비밀번호는 4자 이상이어야 합니다."); return; }
    setBusy(true); setError(null);
    try {
      const saved = editId ? await api.updatePost(editId, { ...values!, password }) : await api.createPost({ ...values!, password });
      router.dismissTo(`/posts/${saved.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={ui.screen} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 16 }} keyboardShouldPersistTaps="handled">
        {POST_FIELDS.map((f) => (
          <View key={f.key}>
            <Text style={ui.label}>{f.label}</Text>
            <TextInput style={ui.input} placeholder={f.placeholder} maxLength={f.max} value={values[f.key]}
              onChangeText={(t) => setValues({ ...values, [f.key]: t })} accessibilityLabel={f.label}
              autoCapitalize={f.url ? "none" : "sentences"} keyboardType={f.url ? "url" : "default"} autoCorrect={!f.url} />
            {f.hint && <Text style={ui.hint}>{f.hint}</Text>}
          </View>
        ))}
        <View>
          <Text style={ui.label}>설명</Text>
          <TextInput style={[ui.input, { minHeight: 160, textAlignVertical: "top" }]} multiline maxLength={10000}
            placeholder="어떤 서비스인지, 어떤 문제를 푸는지, 주요 기능, 기술 스택, 써 보는 방법을 적어 주세요."
            value={values.description} onChangeText={(t) => setValues({ ...values, description: t })} accessibilityLabel="설명" />
          <Text style={ui.hint}>일반 텍스트로 적습니다. 줄바꿈은 그대로 보입니다.</Text>
        </View>
        <View>
          <Text style={ui.label}>비밀번호</Text>
          <TextInput style={ui.input} secureTextEntry value={password} onChangeText={setPassword} maxLength={100}
            accessibilityLabel="비밀번호" autoCapitalize="none" />
          <Text style={ui.hint}>{editId ? "등록할 때 정한 비밀번호" : "수정·삭제할 때 필요합니다 (4자 이상)"}</Text>
        </View>
        {error && <Text style={ui.error} accessibilityLiveRegion="polite">{error}</Text>}
        <View style={{ flexDirection: "row", gap: 8, justifyContent: "flex-end" }}>
          <Button title="취소" onPress={() => router.back()} />
          <Button title={editId ? "저장" : "등록"} primary disabled={busy} onPress={submit} />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
