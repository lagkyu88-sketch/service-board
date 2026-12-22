import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, Image, Linking, Pressable, RefreshControl, StyleSheet, Text, TextInput, View } from "react-native";
import { Stack, router, useFocusEffect } from "expo-router";
import Button from "@/components/Button";
import { api, formatDate, parseVideo, type PostSummary } from "@/lib/api";
import { colors, ui } from "@/lib/theme";

function Card({ post }: { post: PostSummary }) {
  const v = parseVideo(post.demo_url);
  return (
    <Pressable style={[ui.card, styles.card]} onPress={() => router.push(`/posts/${post.id}`)} accessibilityRole="button"
      accessibilityLabel={`${post.title}, ${post.author}`}>
      <View style={styles.thumb}>
        {v?.kind === "youtube" ? <Image source={{ uri: v.thumb }} style={StyleSheet.absoluteFill} resizeMode="cover" />
          : <Text style={styles.thumbText}>▶ 데모 영상</Text>}
      </View>
      <View style={styles.cardBody}>
        <Text style={styles.title}>{post.title}</Text>
        <Text style={ui.muted}>{post.author} · {formatDate(post.created_at)}</Text>
        <Text style={styles.excerpt} numberOfLines={3}>{(post.summary ?? "").replace(/\s+/g, " ").trim()}</Text>
        <View style={styles.foot}>
          <Text style={ui.link} onPress={() => Linking.openURL(post.deploy_url)}>서비스 열기 ↗</Text>
          <Text style={ui.link} onPress={() => Linking.openURL(post.github_url)}>GitHub ↗</Text>
          <Text style={[ui.muted, { marginLeft: "auto" }]}>조회 {post.views} · 댓글 {post.comment_count}</Text>
        </View>
      </View>
    </Pressable>
  );
}

export default function ListScreen() {
  const [query, setQuery] = useState("");
  const [applied, setApplied] = useState("");
  const [posts, setPosts] = useState<PostSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (q: string, p = 1) => {
    try {
      setError(null);
      const d = await api.listPosts({ q, page: p, perPage: 10 });
      setPosts((prev) => (p === 1 || !prev ? d.posts : [...prev, ...d.posts]));
      setTotal(d.total); setPage(d.page); setPages(d.total_pages);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  // 화면에 돌아올 때마다 새로 불러옵니다 (등록·삭제 뒤 반영).
  useFocusEffect(useCallback(() => { load(applied); }, [applied, load]));
  useEffect(() => { setPosts(null); }, [applied]);

  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={{ gap: 6 }}>
        <Text style={ui.h1}>만든 웹 서비스를 소개해 주세요</Text>
        <Text style={ui.muted}>모든 서비스는 GitHub 저장소, 데모 영상, 배포 링크, 저자, 설명을 함께 올립니다.</Text>
      </View>
      <View style={styles.search}>
        <TextInput style={[ui.input, { flex: 1 }]} placeholder="서비스 이름·설명·저자 검색" value={query} onChangeText={setQuery}
          returnKeyType="search" onSubmitEditing={() => setApplied(query.trim())} accessibilityLabel="검색어" />
        <Button title="검색" onPress={() => setApplied(query.trim())} />
      </View>
      <Text style={ui.muted}>{applied ? `"${applied}" 검색 결과 ${total}개` : `총 ${total}개`}</Text>
      {error && <Text style={ui.error}>{error}</Text>}
    </View>
  );

  return (
    <View style={ui.screen}>
      <Stack.Screen options={{ headerRight: () => <Button title="서비스 등록" primary onPress={() => router.push("/posts/new")} /> }} />
      {posts === null && !error ? <ActivityIndicator style={{ marginTop: 40 }} color={colors.primary} /> : (
        <FlatList
          data={posts ?? []}
          keyExtractor={(p) => String(p.id)}
          renderItem={({ item }) => <Card post={item} />}
          ListHeaderComponent={header}
          ListEmptyComponent={<View style={[ui.panel, { alignItems: "center", gap: 12 }]}>
            <Text style={ui.body}>{applied ? "검색 결과가 없습니다." : "아직 소개된 서비스가 없습니다."}</Text>
            <Button title="첫 서비스 등록하기" primary onPress={() => router.push("/posts/new")} />
          </View>}
          contentContainerStyle={{ padding: 16, gap: 16 }}
          onEndReached={() => { if (page < pages) load(applied, page + 1); }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={async () => { setRefreshing(true); await load(applied); setRefreshing(false); }} />}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {},
  thumb: { aspectRatio: 16 / 9, backgroundColor: "#eceef2", alignItems: "center", justifyContent: "center" },
  thumbText: { fontSize: 17, fontWeight: "600", color: "#8a909c" },
  cardBody: { padding: 16, gap: 6 },
  title: { fontSize: 19, fontWeight: "700", color: colors.ink },
  excerpt: { fontSize: 15, lineHeight: 22, color: "#2c3240" },
  foot: { flexDirection: "row", alignItems: "center", gap: 16, marginTop: 6 },
  search: { flexDirection: "row", gap: 8 },
});
