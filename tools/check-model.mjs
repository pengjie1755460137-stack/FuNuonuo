import { readFileSync, readdirSync, lstatSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

export function check(file) {
  if (!file?.endsWith('.model3.json')) throw Error('请选择 .model3.json 文件')
  const data = JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, ''))
  const r = data?.FileReferences
  if (!r?.Moc?.endsWith('.moc3') || !Array.isArray(r.Textures) || !r.Textures.length)
    throw Error('缺少模型或贴图清单')
  const refs = [r.Moc, ...r.Textures]
  for (const key of ['Physics','Pose','UserData','DisplayInfo'])
    if (key in r) refs.push(r[key])
  for (const e of r.Expressions ?? []) refs.push(e.File)
  for (const group of Object.values(r.Motions ?? {})) {
    for (const m of group) {
      refs.push(m.File)
      if (m.Sound) refs.push(m.Sound)
    }
  }
  const errors = []
  for (const name of new Set(refs)) {
    try {
      if (typeof name !== 'string' || !name || /[:\\]/.test(name)) throw Error()
      let path = dirname(resolve(file))
      for (const part of name.split('/')) {
        if (part === '.') continue
        if (!part || part === '..' || !readdirSync(path).includes(part)) throw Error()
        path = join(path, part)
        if (lstatSync(path).isSymbolicLink()) throw Error()
      }
      const stat = lstatSync(path)
      if (!stat.isFile() || !stat.size) throw Error()
    } catch { errors.push(String(name)) }
  }
  if (errors.length) throw Error('请检查文件路径、大小写及内容：' + errors.join('、'))
  return new Set(refs).size
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { console.log('关联文件检查通过，共 ' + check(process.argv[2]) + ' 个文件') }
  catch (e) { console.error(e.message); process.exitCode = 1 }
}
