from kivy.app import App
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget
from kivy.graphics import RenderContext, Mesh, ClearColor, ClearBuffers
from kivy.clock import Clock
from math import sin, cos, radians, tan
import traceback, json, struct, os

Window.size = (960, 540)

VS = '''
#ifdef GL_ES
precision highp float;
#endif
attribute vec3 vPosition;
attribute vec4 vColor;
uniform mat4 modelview_mat;
uniform mat4 projection_mat;
varying vec4 frag_color;
void main(){ frag_color=vColor; gl_Position=projection_mat*modelview_mat*vec4(vPosition,1.0); }
'''
FS = '''
#ifdef GL_ES
precision mediump float;
#endif
varying vec4 frag_color;
void main(){ gl_FragColor=frag_color; }
'''

def flatten(m): return [m[r][c] for c in range(4) for r in range(4)]
def perspective(fov, aspect, near, far):
    f=1.0/tan(radians(fov)/2)
    return [[f/aspect,0,0,0],[0,f,0,0],[0,0,(far+near)/(near-far),(2*far*near)/(near-far)],[0,0,-1,0]]
def look_at(eye,target,up=(0,0,1)):
    from math import sqrt
    def norm(v):
        n=sqrt(sum(x*x for x in v)) or 1
        return tuple(x/n for x in v)
    def sub(a,b): return tuple(a[i]-b[i] for i in range(3))
    def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
    f=norm(sub(target,eye)); s=norm(cross(f,up)); u=cross(s,f)
    return [[s[0],s[1],s[2],-sum(s[i]*eye[i] for i in range(3))],[u[0],u[1],u[2],-sum(u[i]*eye[i] for i in range(3))],[-f[0],-f[1],-f[2],sum(f[i]*eye[i] for i in range(3))],[0,0,0,1]]

class Scene:
    def __init__(self): self.objects=[]; self.camera={'position':(7,-9,6)}; self.frame=1; self.selected=None
    def clear(self): self.objects=[]
    def cube(self,name='Cube',location=(0,0,0),size=1,color=(.2,.65,1,1)):
        s=size/2
        pts=[(-s,-s,-s),(s,-s,-s),(s,s,-s),(-s,s,-s),(-s,-s,s),(s,-s,s),(s,s,s),(-s,s,s)]
        faces=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(3,7,6),(3,6,2),(1,2,6),(1,6,5),(0,4,7),(0,7,3)]
        x,y,z=location; verts=[(a+x,b+y,c+z) for a,b,c in pts]
        self.objects.append({'name':name,'vertices':verts,'faces':faces,'color':tuple(color),'keys':[]})
        return self.objects[-1]
    def plane(self,name='Ground',size=8,z=-1,color=(.18,.42,.24,1)):
        s=size/2; verts=[(-s,-s,z),(s,-s,z),(s,s,z),(-s,s,z)]
        self.objects.append({'name':name,'vertices':verts,'faces':[(0,1,2),(0,2,3)],'color':tuple(color),'keys':[]})
        return self.objects[-1]
    def add_camera(self): return self.camera
    def keyframe(self,obj,frame,location): obj['keys'].append({'frame':int(frame),'location':tuple(location)})
    def mesh_data(self):
        vertices=[]; indices=[]
        for ob in self.objects:
            start=len(vertices)//7; col=ob['color']
            loc=self.position_at(ob, self.frame)
            for p in ob['vertices']: vertices.extend([p[0]+loc[0],p[1]+loc[1],p[2]+loc[2],*col])
            for face in ob['faces']: indices.extend([start+i for i in face])
        return vertices,indices
    def position_at(self,obj,frame):
        keys=sorted(obj.get('keys',[]),key=lambda k:k['frame'])
        if not keys: return (0,0,0)
        if frame<=keys[0]['frame']: return keys[0]['location']
        if frame>=keys[-1]['frame']: return keys[-1]['location']
        for a,b in zip(keys,keys[1:]):
            if a['frame']<=frame<=b['frame']:
                t=(frame-a['frame'])/max(1,b['frame']-a['frame'])
                return tuple(a['location'][i]*(1-t)+b['location'][i]*t for i in range(3))
        return (0,0,0)
    def export_obj(self,path):
        root=os.path.splitext(path)[0]; mtl=root+'.mtl'; offset=1
        with open(path,'w') as f:
            f.write('mtllib '+os.path.basename(mtl)+'\n')
            for ob in self.objects:
                f.write('\no '+ob['name'].replace(' ','_')+'\n')
                for v in ob['vertices']: f.write('v %.6f %.6f %.6f\n'%v)
                f.write('usemtl '+ob['name'].replace(' ','_')+'\n')
                for face in ob['faces']: f.write('f '+' '.join(str(i+offset) for i in face)+'\n')
                offset+=len(ob['vertices'])
        with open(mtl,'w') as f:
            for ob in self.objects:
                r,g,b,a=ob['color']; n=ob['name'].replace(' ','_')
                f.write(f'newmtl {n}\nKd {r} {g} {b}\nd {a}\n\n')
        return path
    def export_glb(self,path):
        # Minimal valid glTF 2.0 binary: one mesh with per-vertex positions and vertex colors.
        positions=[]; colors=[]; indices=[]; meshes=[]; materials=[]; accessors=[]; views=[]; chunks=[]; offset=0
        for ob in self.objects:
            base=len(positions)//3
            for x,y,z in ob['vertices']: positions += [float(x),float(y),float(z)]; colors += list(ob['color'][:3])
            for face in ob['faces']: indices += [base+i for i in face]
        if not positions: raise ValueError('Scene has no geometry')
        def add_blob(data,target):
            nonlocal offset
            while offset%4: chunks.append(b'\0'); offset+=1
            start=offset; chunks.append(data); offset+=len(data); views.append({'buffer':0,'byteOffset':start,'byteLength':len(data),'target':target}); return len(views)-1
        pblob=struct.pack('<%sf'%len(positions),*positions); cblob=struct.pack('<%sf'%len(colors),*colors); iblob=struct.pack('<%sI'%len(indices),*indices)
        pv=add_blob(pblob,34962); cv=add_blob(cblob,34962); iv=add_blob(iblob,34963)
        xs=positions[0::3]; ys=positions[1::3]; zs=positions[2::3]
        accessors=[{'bufferView':pv,'componentType':5126,'count':len(positions)//3,'type':'VEC3','min':[min(xs),min(ys),min(zs)],'max':[max(xs),max(ys),max(zs)]},{'bufferView':cv,'componentType':5126,'count':len(colors)//3,'type':'VEC3'},{'bufferView':iv,'componentType':5125,'count':len(indices),'type':'SCALAR'}]
        doc={'asset':{'version':'2.0','generator':'Pytho3D'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0}],'meshes':[{'primitives':[{'attributes':{'POSITION':0,'COLOR_0':1},'indices':2,'mode':4}]}],'buffers':[{'byteLength':offset}],'bufferViews':views,'accessors':accessors}
        js=json.dumps(doc,separators=(',',':')).encode(); js+=b' '*((4-len(js)%4)%4); binary=b''.join(chunks); binary+=b'\0'*((4-len(binary)%4)%4)
        total=12+8+len(js)+8+len(binary)
        with open(path,'wb') as f:
            f.write(struct.pack('<4sII',b'glTF',2,total)); f.write(struct.pack('<I4s',len(js),b'JSON')); f.write(js); f.write(struct.pack('<I4s',len(binary),b'BIN\0')); f.write(binary)
        return path

class Viewport(Widget):
    def __init__(self,scene,**kw):
        super().__init__(**kw); self.scene=scene; self.canvas=RenderContext(use_parent_projection=False,use_parent_modelview=False); self.canvas.shader.vs=VS; self.canvas.shader.fs=FS
        self.angle=35; self.distance=10; self.camz=5; self.last=None
        Clock.schedule_interval(self.draw,1/30)
    def draw(self,dt):
        w=max(1,self.width); h=max(1,self.height); eye=(self.distance*cos(radians(self.angle)),self.distance*sin(radians(self.angle)),self.camz)
        self.canvas['modelview_mat']=flatten(look_at(eye,(0,0,0))); self.canvas['projection_mat']=flatten(perspective(55,w/h,.1,200)); self.canvas.clear()
        verts,inds=self.scene.mesh_data()
        with self.canvas:
            ClearColor(.035,.05,.075,1); ClearBuffers(clear_color=True,clear_depth=True)
            if verts: Mesh(vertices=verts,indices=inds,fmt=[('vPosition',3,'float'),('vColor',4,'float')],mode='triangles')
    def on_touch_down(self,t):
        if self.collide_point(*t.pos): self.last=t.pos; return True
        return super().on_touch_down(t)
    def on_touch_move(self,t):
        if self.last:
            self.angle+=(t.x-self.last[0])*.5; self.camz=max(1,self.camz+(t.y-self.last[1])*.025); self.last=t.pos; return True
        return super().on_touch_move(t)
    def on_touch_up(self,t): self.last=None; return super().on_touch_up(t)

DEFAULT_SCRIPT='''# Pytho3D scene script — press RUN SCRIPT\nscene.clear()\nscene.plane(name="Ground", size=10, z=-1)\ncube = scene.cube(name="Blue Cube", location=(0,0,0), size=2, color=(0.15,0.55,1,1))\nscene.cube(name="Orange Cube", location=(3,0,0), size=1.2, color=(1,0.35,0.08,1))\nscene.keyframe(cube, 1, (0,0,0))\nscene.keyframe(cube, 60, (3,0,0))\n'''

class Pytho3DApp(App):
    def build(self):
        self.title='Pytho3D Studio'; self.scene=Scene(); self.scene.plane(); self.scene.cube()
        root=BoxLayout(orientation='vertical',padding=5,spacing=4)
        bar=BoxLayout(size_hint_y=None,height=42,spacing=5)
        bar.add_widget(Label(text='PYTHO3D STUDIO',bold=True,size_hint_x=.35))
        for txt,fn in [('RUN SCRIPT',self.run_script),('EXPORT GLB',self.export_glb),('EXPORT OBJ',self.export_obj)]:
            b=Button(text=txt,size_hint_x=.18); b.bind(on_release=fn); bar.add_widget(b)
        root.add_widget(bar)
        work=BoxLayout(spacing=5)
        left=BoxLayout(orientation='vertical',size_hint_x=.40,spacing=3)
        left.add_widget(Label(text='PYTHON SCRIPT EDITOR',size_hint_y=None,height=26,bold=True))
        self.editor=TextInput(text=DEFAULT_SCRIPT,multiline=True,tab_width=4,font_size=14,background_color=(.055,.07,.1,1),foreground_color=(.9,.94,1,1))
        left.add_widget(self.editor)
        left.add_widget(Label(text='COMMAND TERMINAL',size_hint_y=None,height=25,bold=True))
        self.command=TextInput(text='scene.cube(name="Terminal Cube", location=(0,2,0), size=1)',multiline=False,size_hint_y=None,height=42,font_size=13)
        left.add_widget(self.command)
        run=Button(text='RUN COMMAND',size_hint_y=None,height=42); run.bind(on_release=self.run_command); left.add_widget(run)
        work.add_widget(left)
        right=BoxLayout(orientation='vertical',spacing=3)
        right.add_widget(Label(text='3D VIEWPORT  •  Drag to orbit / Zoom buttons below',size_hint_y=None,height=26,bold=True))
        self.view=Viewport(self.scene); right.add_widget(self.view)
        zoom=BoxLayout(size_hint_y=None,height=38,spacing=4)
        for txt,delta in [('ZOOM +',-1),('ZOOM -',1)]:
            b=Button(text=txt); b.bind(on_release=lambda _,d=delta:setattr(self.view,'distance',max(3,min(35,self.view.distance+d)))); zoom.add_widget(b)
        right.add_widget(zoom); work.add_widget(right); root.add_widget(work)
        timeline=BoxLayout(size_hint_y=None,height=42,spacing=5)
        self.playing=False
        play=Button(text='PLAY / PAUSE',size_hint_x=None,width=120); play.bind(on_release=self.toggle_play); timeline.add_widget(play)
        timeline.add_widget(Label(text='FRAME',size_hint_x=None,width=55))
        self.frame_slider=Slider(min=1,max=120,value=1,step=1); self.frame_slider.bind(value=self.set_frame); timeline.add_widget(self.frame_slider)
        self.object_picker=Spinner(text='Select Object',values=(),size_hint_x=None,width=160); self.object_picker.bind(text=self.select_object); timeline.add_widget(self.object_picker)
        root.add_widget(timeline)
        Clock.schedule_interval(self.tick,1/24)
        self.refresh_objects()
        self.status=Label(text='Ready • Android landscape studio',size_hint_y=None,height=25)
        root.add_widget(self.status); return root
    def run_script(self,*_):
        try:
            env={'scene':self.scene,'__builtins__':{'range':range,'len':len,'min':min,'max':max,'abs':abs,'float':float,'int':int,'str':str,'tuple':tuple,'print':print}}
            exec(compile(self.editor.text,'<Pytho3D Script>','exec'),env,env)
            self.refresh_objects(); self.status.text=f'Script executed • {len(self.scene.objects)} objects'
        except Exception: self.status.text='Script error: '+traceback.format_exc().splitlines()[-1]
    def run_command(self,*_):
        try:
            env={'scene':self.scene,'__builtins__':{'range':range,'len':len,'min':min,'max':max,'abs':abs,'float':float,'int':int,'str':str,'tuple':tuple}}
            exec(compile(self.command.text,'<Pytho3D Terminal>','exec'),env,env)
            self.refresh_objects(); self.status.text=f'Command executed • {len(self.scene.objects)} objects'
        except Exception: self.status.text='Terminal error: '+traceback.format_exc().splitlines()[-1]
    def refresh_objects(self):
        names=[o['name'] for o in self.scene.objects]
        self.object_picker.values=names
        if names and self.object_picker.text not in names: self.object_picker.text=names[-1]
    def select_object(self,spinner,name):
        self.scene.selected=next((o for o in self.scene.objects if o['name']==name),None)
        if name: self.status.text='Selected: '+name
    def set_frame(self,slider,value):
        self.scene.frame=int(value)
        self.status.text=f'Timeline frame: {self.scene.frame}'
    def toggle_play(self,*_): self.playing=not self.playing
    def tick(self,dt):
        if self.playing:
            self.scene.frame += 1
            if self.scene.frame>120: self.scene.frame=1
            self.frame_slider.value=self.scene.frame
    def export_glb(self,*_): self._export('Pytho3D_Scene.glb','glb')
    def export_obj(self,*_): self._export('Pytho3D_Scene.obj','obj')
    def _export(self,name,kind):
        try:
            path=os.path.join(self.user_data_dir,name)
            (self.scene.export_glb if kind=='glb' else self.scene.export_obj)(path)
            self.status.text='Exported: '+path
        except Exception: self.status.text='Export error: '+traceback.format_exc().splitlines()[-1]

if __name__=='__main__': Pytho3DApp().run()
