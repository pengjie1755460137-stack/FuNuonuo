import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { check } from '../tools/check-model.mjs'

for (const [label, texture, motion, ok] of [
  ['完整引用','a.png','idle.json',true],
  ['大小写不符','A.png','idle.json',false],
  ['越界路径','../a.png','idle.json',false],
  ['缺失动作','a.png','missing.json',false],
  ['空贴图','empty.png','idle.json',false]
]) test(label, t => {
  const dir = mkdtempSync(join(tmpdir(),'nuonuo-'))
  t.after(() => rmSync(dir,{recursive:true}))
  for (const f of ['a.moc3','a.png','idle.json','empty.png'])
    writeFileSync(join(dir,f), f === 'empty.png' ? '' : 'fixture')
  const file = join(dir,'a.model3.json')
  writeFileSync(file,JSON.stringify({FileReferences:{
    Moc:'a.moc3',Textures:[texture],Motions:{Idle:[{File:motion}]}
  }}))
  if (ok) assert.equal(check(file),3)
  else assert.throws(() => check(file),/请检查/)
})
