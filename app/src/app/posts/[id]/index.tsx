import { useCallback, useRef, useState } from "react";
import { ActivityIndicator, KeyboardAvoidingView, Linking, Platform, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Stack, router, useFocusEffect, useLocalSearchParams } from "expo-router";
import Button from "@/components/Button";
import DemoVideo from "@/components/DemoVideo";
import { api, formatDate, shortUrl, type Post } from "@/lib/api";
import { colors, ui } from "@/lib/theme";

function LinkBox({ label, url }: { label: string; url: string }) {
  return (
    <View style={styles.linkbox}>
      <Text style={ui.muted}>{label}</Text>
      <Text style={ui.link} numberOfLines={1} onPress={() => Linking.openURL(url)} accessibilityRole="link">{shortUrl(url)} ↗</Text>
    </View>
  );
}

export default function DetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [post, setPost] = useState<Post | null>(null);
  const [error, setError] = useState<string | null>(null);
  const counted = useRef(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePw, setDeletePw] = useState("");
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [author, setAuthor] = useState("");
  const [content, setContent] = useState("");
  const [commentError, setCommentError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const countView = !counted.current; // 조회수는 처음 열 때만 올립니다
      counted.current = true;
      setPost(await api.getPost(id, countView));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);
  useFocusEffect(useCallback(() => { load(); }, [load]));

  if (error) return <Text style={[ui.error, { padding: 16 }]}>{error}</Text>;
  if (!post) return <ActivityIndicator style={{ marginTop: 40 }} color={colors.primary} />;

  async function remove() {
    setBusy(true); setDeleteError(null);
    try {
      await api.deletePost(post!.id, deletePw);
      router.back();
    } catch (e) {
      setDeleteError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function comment() {
    if (!content.trim()) { setCommentError("댓글 내용을 적어 주세요."); return; }
    setBusy(true); setCommentError(null);
    try {
      await api.addComment(post!.id, content, author);
      setContent("");
      await load();
    } catch (e) {
      setCommentError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={ui.screen} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Stack.Screen options={{ title: post.title }} />
      <ScrollView contentContainerStyle={{ padding: 16, gap: 16 }} keyboardShouldPersistTaps="handled">
        <View style={[ui.panel, { gap: 14 }]}>
          <Text style={ui.h1}>{post.title}</Text>
          <Text style={ui.muted}>저자 <Text style={{ color: colors.ink, fontWeight: "600" }}>{post.author}</Text>   {formatDate(post.created_at)}   조회 {post.views}</Text>
          <DemoVideo url={post.demo_url} title={post.title} />
          <View style={{ gap: 8 }}>
            <LinkBox label="배포 링크" url={post.deploy_url} />
            <LinkBox label="GitHub" url={post.github_url} />
            <LinkBox label="데모 영상" url={post.demo_url} />
          </View>
          <Text style={ui.h2}>설명</Text>
          <Text style={ui.body} selectable>{post.description}</Text>
          <View style={styles.actions}>
            <Button title="수정" onPress={() => router.push(`/posts/${post.id}/edit`)} />
            <Button title="삭제" danger onPress={() => { setDeleteOpen(!deleteOpen); setDeleteError(null); }} />
          </View>
          {deleteOpen && (
            <View style={styles.deleteBox}>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <TextInput style={[ui.input, { flex: 1 }]} placeholder="비밀번호" secureTextEntry autoFocus value={deletePw}
                  onChangeText={setDeletePw} accessibilityLabel="삭제 비밀번호" autoCapitalize="none" />
                <Button title="삭제 확인" primary disabled={busy || !deletePw} onPress={remove} />
              </View>
              {deleteError && <Text style={ui.error} accessibilityLiveRegion="polite">{deleteError}</Text>}
            </View>
          )}
        </View>

        <View style={[ui.panel, { gap: 12 }]}>
          <Text style={ui.h2}>댓글 {post.comments.length}</Text>
          {post.comments.map((c) => (
            <View key={c.id} style={styles.comment}>
              <Text style={ui.muted}><Text style={{ color: colors.ink, fontWeight: "700" }}>{c.author}</Text> · {formatDate(c.created_at)}</Text>
              <Text style={ui.body}>{c.content}</Text>
            </View>
          ))}
          <TextInput style={ui.input} placeholder="이름 (비우면 익명)" maxLength={50} value={author} onChangeText={setAuthor}
            accessibilityLabel="이름 (비우면 익명)" />
          <TextInput style={[ui.input, { minHeight: 90, textAlignVertical: "top" }]} multiline maxLength={2000}
            placeholder="써 본 소감이나 피드백을 남겨 주세요" value={content} onChangeText={setContent} accessibilityLabel="댓글 내용" />
          {commentError && <Text style={ui.error}>{commentError}</Text>}
          <View style={{ alignItems: "flex-end" }}><Button title="댓글 등록" primary disabled={busy} onPress={comment} /></View>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  linkbox: { borderWidth: 1, borderColor: colors.line, borderRadius: 10, paddingHorizontal: 14, paddingVertical: 10, gap: 2 },
  actions: { flexDirection: "row", gap: 8, justifyContent: "flex-end" },
  deleteBox: { borderWidth: 1, borderColor: colors.line, borderRadius: 12, padding: 12, backgroundColor: "#fafbfc" },
  comment: { borderTopWidth: 1, borderTopColor: colors.line, paddingTop: 10, gap: 4 },
});
