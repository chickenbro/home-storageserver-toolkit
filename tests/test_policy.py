import unittest, admin
class Policy(unittest.TestCase):
 def test_roles(self):
  for r,m in zip(admin.roles,['none','rw','rw','rw','ro','none','none']):
   self.assertEqual(admin.mode({'roles':[r],'projects':['PRJ001']},'PRJ001'),m)
 def test_scope(self):
  u={'roles':['Designer'],'projects':['PRJ001']}
  self.assertEqual(admin.mode(u,'PRJ002'),'none')
  self.assertEqual(admin.mode(u,'LIBRARY'),'ro')
  u['disabled']=True
  self.assertEqual(admin.mode(u,'PRJ001'),'none')
