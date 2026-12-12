// Three-axis parity rasterizer. Discard odd crossing counts per ray.
// The caller uses at least two votes for a candidate interior sample.
#include <vector>
#include <algorithm>
#include <cmath>
using namespace std;
extern "C" void grid(double *v,int faces,int *n,unsigned char *out){
  int stride[]={n[1]*n[2],n[2],1};
  for(int z=0;z<3;++z){
    int x=(z+1)%3,y=(z+2)%3;
    vector<vector<double>> hits(n[x]*n[y]);
    for(int f=0;f<faces;++f){
      double *a=v+9*f,*b=a+3,*c=b+3;
      double u=b[x]-a[x],w=c[x]-a[x],s=b[y]-a[y],t=c[y]-a[y];
      double det=u*t-w*s;
      if(abs(det)<1.e-10)continue;
      int i0=ceil(min({a[x],b[x],c[x]})),i1=floor(max({a[x],b[x],c[x]}));
      int j0=ceil(min({a[y],b[y],c[y]})),j1=floor(max({a[y],b[y],c[y]}));
      for(int i=i0;i<=i1;++i)for(int j=j0;j<=j1;++j){
        double r=((i-a[x])*t-(j-a[y])*w)/det;
        double q=((j-a[y])*u-(i-a[x])*s)/det;
        if(r>=0 && q>=0 && r+q<=1)
          hits[i*n[y]+j].push_back(a[z]+r*(b[z]-a[z])+q*(c[z]-a[z]));
      }
    }
    for(int i=0;i<n[x];++i)for(int j=0;j<n[y];++j){
      auto &h=hits[i*n[y]+j];
      if(h.empty() || h.size()%2)continue;
      sort(h.begin(),h.end());
      for(size_t m=0;m<h.size();m+=2)
        for(int k=ceil(h[m]+1.e-6);k<h[m+1]-1.e-6;++k)
          ++out[i*stride[x]+j*stride[y]+k*stride[z]];
    }
  }
}
