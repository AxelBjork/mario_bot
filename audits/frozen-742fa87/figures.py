"""Sections from actual LDraw edges and interior samples, no hand-drawn intersections."""
from parts import *
from studs import section
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.ticker import MultipleLocator
from matplotlib.lines import Line2D

ink='#152f47'; orange='#d45723'; blue='#095d87'; red='#ca1645'
plt.rcParams.update({'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink,
                     'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#c6ccd4',
                     'font.family':'DejaVu Sans','font.size':10})
def panel(ax,first,second,y,xlim,zlim,step,title):
    for p,color in [(first,orange),(second,blue)]:
        ax.add_collection(LineCollection(section(p.mesh,y),colors=color,linewidth=1.65))
    ax.set_xlim(xlim); ax.set_ylim(zlim);ax.set_aspect('equal')
    ax.set_title(title,fontsize=11.5,loc='left',fontweight='bold',pad=10)
    ax.set_xlabel('X   ·   LDU');ax.set_ylabel('Z   ·   LDU')
    ax.xaxis.set_major_locator(MultipleLocator(step))
    ax.yaxis.set_major_locator(MultipleLocator(step))
    ax.grid(True,alpha=.16)
def seats():
    fig,aa=plt.subplots(3,2,figsize=(11,12.5))
    data=[
      (921,923,-23.814,(-248,-147),(302,358),20,'A    Left nose    /    3002 into 3020'),
      (1108,1113,-59.814,(-126,-43),(149,211),20,'B    Left bolster    /    3036 into 3021'),
      (1114,1065,-75.814,(-128,-80),(163,197),10,'C    Left cap    /    3022 into 7126'),
      (1152,1153,-43.814,(80,140),(227,293),20,'D    Right coaming    /    3021 into 15068'),
      (90,114,56.186,(-45,45),(362,413),20,'E    Stand stop    /    3020 into 3623'),
      (435,446,-39.814,(39,81),(439,481),10,'F    Rack pivot    /    3738 vs 32123b')]
    for ax,(i,j,y,x,z,s,t) in zip(aa.flat,data):
        d=sline if i==90 else byline
        panel(ax,d[i],d[j],y,x,z,s,t)
    fig.text(.06,.965,'Studs crossing walls, posts and bush flanges',fontsize=20,weight='bold')
    fig.text(.06,.938,'Horizontal cuts 1.814 LDU above the stud bases     /     20 LDU = 8 mm     /     +Z forward')
    fig.legend(handles=[Line2D([0],[0],color=c,lw=2,label=l)for c,l in [(orange,'Supporting studs'),(blue,'Upper part in section')]],loc='upper left',bbox_to_anchor=(.05,.935),ncol=2,frameon=False)
    fig.subplots_adjust(left=.09,right=.96,top=.874,bottom=.055,wspace=.31,hspace=.48)
    fig.savefig(HERE/'seating.png',dpi=166);plt.close(fig)

def path_plot():
    a=byline
    fig,aa=plt.subplots(2,2,figsize=(11.5,8.35))
    data=[(a[203].move(-20*Y),a[202],20.22,(-114,-25),(152,208),20,'A    Hub 20 LDU above seat   /   K203 vs K202'),
          (a[433].move(-8*Y),a[334],-51.2,(-47,7),(452,488),10,'B    Rack 8 LDU above seat   /   K433 vs K334'),
          (a[28].move(10*X),a[26],-39.5,(-169,-109),(-19,19),10,'C    Drive rail past collar   /   K28 vs K26'),
          (a[328].move(-10*X),a[326],-39.5,(-70,-10),(611,649),10,'D    88013 pin through rail   /   K328 vs K326')]
    for ax,row in zip(aa.flat,data):panel(ax,*row)
    fig.text(.06,.942,'Obstructions during assembly',fontsize=20,weight='bold')
    fig.text(.06,.898,'Intermediate positions along the stated insertion paths     /     K numbers are kart MPD lines')
    fig.legend(handles=[Line2D([0],[0],color=c,lw=2,label=l)for c,l in [(orange,'Connector, tile or pin'),(blue,'Fork, roof brick or rail')]],loc='upper left',bbox_to_anchor=(.05,.89),ncol=2,frameon=False)
    fig.subplots_adjust(left=.085,right=.97,top=.78,bottom=.08,wspace=.23,hspace=.48)
    fig.savefig(HERE/'insertion.png',dpi=166);plt.close(fig)

def bumper():
    fig,ax=plt.subplots(figsize=(11.5,4.7))
    a=byline
    for i in [468,527,284,296,521,522,532,533,534,535,539,540,545,550,551,564,565,566,567,570,571,576,577]:
        p=a[i]
        ax.add_collection(LineCollection(section(p.mesh,20.43),colors=blue if i not in (521,522) else red,linewidth=1.35))
    for i,dx in [(299,40),(302,-40)]:
        p=a[i].move(dx*X)
        ax.add_collection(LineCollection(section(p.mesh,20.43),colors=orange,linewidth=1.65))
    for x,num in [(-70,522),(70,521)]:
        ax.annotate('K'+str(num)+'    3622',xy=(x,638),xytext=(x,657),ha='center',color=red,weight='bold',arrowprops=dict(arrowstyle='->',color=red))
    for x,z,label in [(110,600,'K299'),(-110,620,'K302')]:
        ax.annotate(label,xy=(x*.77,z),xytext=(x*1.35,z+7),color=orange,ha='center',weight='bold',arrowprops=dict(arrowstyle='->',color=orange))
    ax.set_xlim(-170,170);ax.set_ylim(568,663);ax.set_aspect('equal')
    ax.set_xlabel('X   ·   LDU');ax.set_ylabel('Z   ·   LDU')
    ax.grid(True,alpha=.16)
    fig.text(.07,.92,'Bumper lock axles cannot pass through the retained side bricks',fontsize=17,weight='bold')
    fig.text(.07,.84,'Two example approaches, each 40 LDU short of home    /    Y = 20.43    /    selected shell parts, spacers hidden')
    fig.subplots_adjust(left=.085,right=.97,top=.81,bottom=.15)
    fig.savefig(HERE/'bumper.png',dpi=166);plt.close(fig)

if __name__=='__main__':
    seats()
    path_plot()
    bumper()
