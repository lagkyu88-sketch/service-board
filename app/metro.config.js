// 저장소 루트의 shared/(웹과 함께 쓰는 API 코드)를 Metro가 읽을 수 있게 합니다.
const path = require("path");
const { getDefaultConfig } = require("expo/metro-config");

const config = getDefaultConfig(__dirname);
config.watchFolders = [path.resolve(__dirname, "../shared")];
module.exports = config;
