from abdomen import *
v=shape()
organs(v)
m={'VH_F_Linea_alba':linea()}
for s in [1,-1]:v["VH_F_Retromammary_connective_tissue_"+("left" if s==1 else "right")]=sliding_plane(v,s)
save('nv',v)
save('nm',m)
