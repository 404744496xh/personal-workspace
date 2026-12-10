import { test } from 'node:test'
import assert from 'node:assert/strict'
import { normalizeTitle, titleSimilarity, SIMILARITY_THRESHOLD } from '../dist/similarity.js'

const isSimilar = (a, b) => titleSimilarity(a, b) >= SIMILARITY_THRESHOLD

test('normalizeTitle 忽略大小写、空格与标点', () => {
  assert.equal(normalizeTitle(' 修复 Bug！'), '修复bug')
  assert.equal(normalizeTitle('Fix: Login Timeout'), 'fixlogintimeout')
})

test('相同标题相似度为 1', () => {
  assert.equal(titleSimilarity('修复登录超时', '修复 登录 超时'), 1)
})

test('措辞不同的同一件事会被判为相似', () => {
  assert.ok(isSimilar('修复登录超时', '解决登录超时问题'))
  assert.ok(isSimilar('修复登录页超时', '修复登录超时'))
  assert.ok(isSimilar('新增用户导出功能', '新增用户导入功能'))
  assert.ok(isSimilar('岗位列表接口支持批量名称搜索', '岗位列表支持批量名称搜索'))
})

test('包含关系在长标题上判为相似', () => {
  assert.ok(isSimilar('用户列表支持筛选', '用户列表支持筛选和导出'))
})

test('不相干标题不会被判为相似', () => {
  assert.ok(!isSimilar('修复登录超时', '新增用户导出功能'))
  assert.ok(!isSimilar('部署插件到生产环境', '优化数据库连接池'))
  assert.ok(!isSimilar('', '修复登录超时'))
})
