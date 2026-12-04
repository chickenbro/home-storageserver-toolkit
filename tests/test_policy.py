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

 def test_multi_role(self):
  u={'roles':['Designer','Viewer','Accountant'],'projects':['PRJ001']}
  self.assertEqual(admin.mode(u,'PRJ001'),'rw')
  self.assertEqual(admin.mode(u,'PRJ002'),'none')
  self.assertEqual(admin.mode(u,'FINANCE'),'rw')
  self.assertEqual(admin.mode(u,'LIBRARY'),'ro')
  u['roles'].remove('Designer')
  self.assertEqual(admin.mode(u,'PRJ001'),'ro')
  u['roles'].append('Director')
  self.assertEqual(admin.mode(u,'PRJ002'),'rw')
  u['disabled']=True
  for p in ['PRJ001','PRJ002','FINANCE','LIBRARY']:
   self.assertEqual(admin.mode(u,p),'none')
