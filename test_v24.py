import unittest, sqlite3
from unittest.mock import MagicMock, patch
from asistente import (Assistant, RETIRE_SCHEMA, category_prefix, retire_plan, retire_sequence)

class V24Tests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(key=k,name='NO USAR '+k,line='GENERAL') for k in ('A-1','B-2','C-3')]
        self.get={r['key']:r for r in self.rows}.get
    def test_category_prefix(self):
        self.assertEqual(category_prefix('MAZAS PARA RUEDAS', ['MAZAS PARA RUEDAS','BATERIAS']),'MAZAS P')
        self.assertEqual(category_prefix('BANDAS DE TIEMPO',['BANDAS DE TIEMPO','BANDAS DE MOTOR']),'BANDAS DE T')
        self.assertEqual(category_prefix('BATERIAS',[]),'BATERIAS')
        self.assertEqual(category_prefix('ABC',['ABC']),'ABC')
        self.assertEqual(category_prefix('BANDAS',['BANDAS','BANDAS DE TIEMPO']),'BANDAS')
    def test_number_and_sequences(self):
        rows=retire_plan(self.rows,1,'Nombre y clave',self.get,[])
        self.assertEqual([r['new_key'] for r in rows],['000000001','000000002','000000003'])
        self.assertEqual(rows[2]['new_name'],'ZZZ(DESCONTINUADO3)')
        prefix=[('key','f3'),('text','A-1')]+[('key','enter')]*3+[('hotkey','ctrl+m'),('key','enter')]
        tail=[('key','enter'),('key','right')]+[('key','enter')]*4+[('text','000000001'),('key','enter')]
        self.assertEqual(retire_sequence(rows[0],True),prefix+[('text','ZZZ(DESCONTINUADO1)')]+tail+[('key','f11')])
        self.assertNotIn(('key','f11'),retire_sequence(rows[0]))
        self.assertEqual(retire_sequence(retire_plan(self.rows,1,'Solo clave',self.get,[])[0],True),prefix+tail+[('key','f11')])
        self.assertEqual(retire_sequence(retire_plan(self.rows,1,'Solo nombre',self.get,[])[0],True),prefix+[('text','ZZZ(DESCONTINUADO1)'),('key','f11')])
    def test_reject(self):
        for rows,start,get,history in [([dict(key='X',name='ACTIVO',line='')],1,self.get,[]),(self.rows,999999998,self.get,[]),(self.rows,1,lambda k: {'key':k},[]),(self.rows,1,self.get,[dict(old_key='A-1',new_key='000000001',new_name='ZZZ(DESCONTINUADO1)',mode='Nombre y clave',state='Interrumpido / revisar')])]:
            with self.assertRaises(ValueError):retire_plan(rows,start,'Nombre y clave',get,history)
    def fake(self):
        a=Assistant.__new__(Assistant);a.db=sqlite3.connect(':memory:');a.db.row_factory=sqlite3.Row
        a.db.executescript('CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);CREATE TABLE catalog(key TEXT PRIMARY KEY,name TEXT,line TEXT);CREATE TABLE log(action TEXT,key TEXT,detail TEXT);'+RETIRE_SCHEMA+';')
        a.db.executemany('INSERT INTO catalog VALUES(:key,:name,:line)',self.rows);a.db.commit()
        a.retire_rows=retire_plan(self.rows,1,'Nombre y clave',a.get,[]);a.delay=.3
        for method in ('remote_window','check_remote','keys_send','send_text','remote_pause','refresh','root','pga','status'):setattr(a,method,MagicMock())
        a.remote_window.return_value=123;a.busy=True
        return a
    def test_run_and_confirmation(self):
        a=self.fake();a.retire_save=True
        with patch('asistente.messagebox.showinfo'):a.run_retire()
        self.assertEqual(a.get('A-1')['name'],'NO USAR A-1')
        self.assertEqual([r['state'] for r in a.db.execute('SELECT * FROM retire_log')],['F11 enviado / revisar']*3)
        self.assertEqual(a.setting('retire_next'),'4')
        self.assertEqual([x.args[0] for x in a.keys_send.call_args_list].count(['f11']),3)
        a.keys=MagicMock(return_value=['A-1'])
        with patch('asistente.messagebox.askyesno',return_value=True):a.retire_confirm()
        self.assertIsNone(a.get('A-1'));self.assertEqual(a.get('000000001')['name'],'ZZZ(DESCONTINUADO1)')
        a.db.close()
    def test_no_save_and_abort(self):
        for real in (False,True):
            a=self.fake();a.retire_save=real
            if not real:a.retire_rows=a.retire_rows[:1]
            else:
                def send(v):
                    if v=='B-2':raise RuntimeError('Escape')
                a.send_text.side_effect=send
            with patch('asistente.messagebox.showinfo'):a.run_retire()
            self.assertEqual([x.args[0] for x in a.keys_send.call_args_list].count(['f11']),1 if real else 0)
            self.assertEqual([r['state'] for r in a.db.execute('SELECT * FROM retire_log')],['F11 enviado / revisar','Interrumpido / revisar'] if real else [])
            self.assertEqual(a.setting('retire_next','1'),'3' if real else '1');a.db.close()
    def test_fast_text_and_legacy(self):
        for delay in (.3,.5):
            a=Assistant.__new__(Assistant);a.delay=delay;a.mode='Teclear';a.check_remote=MagicMock();a.pga=MagicMock()
            with patch('asistente.time.sleep'):a.send_text('001')
            self.assertEqual([c.kwargs for c in a.pga.write.call_args_list],[{'_pause':False} if delay<.5 else {}]*3)
            self.assertEqual([c.args[0] for c in a.pga.write.call_args_list],list('001'))

if __name__=='__main__':unittest.main()
