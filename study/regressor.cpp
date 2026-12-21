// Regression follow-up. Reuse the fixed hidden width, minibatches, generator
// and dense linear algebra of the classifier. The output is now a scalar.
#include "mlp.cpp"

namespace {
double absolute_error(const double *x, int d, const double *w, double target,
                      double slope, double drop, RNG *rng, double *grad) {
    const int end = (d+1)*width;
    double h[width], dy[width], prediction;
    mat(x, d, w, width, h);
    for (int j=0; j<width; ++j) {
        dy[j] = h[j]>0 ? 1.0 : slope;
        if (rng) dy[j] *= unit(*rng)<drop ? 0.0 : 1.0/(1.0-drop);
        h[j] *= dy[j];
    }
    mat(h, width, w+end, 1, &prediction);
    const double residual = prediction-target;
    if (grad) {
        // Huber gradient on training targets. Evaluate with absolute error.
        const double delta = std::clamp(residual, -1.0, 1.0);
        grad[end+width] += delta;
        for (int j=0; j<width; ++j) {
            grad[end+j] += delta*h[j];
            dy[j] *= delta*w[end+j];
            grad[d*width+j] += dy[j];
        }
        for (int i=0; i<d; ++i)
            for (int j=0; j<width; ++j) grad[i*width+j] += x[i]*dy[j];
    }
    return std::abs(residual);
}
} // namespace

extern "C" int regress(int d, int k, const double *cfg, uint32_t seed,
                       const double *x, const double *y, int n, double *w,
                       int first, int until, int horizon, const double *v, const double *z,
                       int nv, bool last_only, double *scores) {
    if (k!=1 || d<1 || n<1 || nv<1 || first<0 || first>=until || until>horizon) return 1;
    using clock = std::chrono::steady_clock;
    using ns = std::chrono::nanoseconds;
    const auto start=clock::now();
    ns scoring{0};
    const int off=(d+1)*width, p=off+width+1;
    if (!first) {
        std::fill(w,w+2*p,0);
        RNG init(seed);
        for (int j=0; j<d*width; ++j) w[j]=(2*unit(init)-1)*std::sqrt(6.0/(d+width));
        for (int j=0; j<width; ++j) w[off+j]=(2*unit(init)-1)*std::sqrt(6.0/(width+1));
    }
    std::vector<double> grad(p);
    for (int t=first; t<until; ++t) {
        RNG gen(seed+uint32_t(t+1)*2654435761u);
        for (int u=0; u<updates; ++u) {
            std::fill(grad.begin(),grad.end(),0);
            for (int b=0; b<batch; ++b) {
                int i=int(unit(gen)*n);
                absolute_error(x+i*d,d,w,y[i],cfg[4],cfg[3],&gen,grad.data());
            }
            double mass=0;
            for (double g:grad) mass+=g*g;
            const double norm=std::max(double(batch),std::sqrt(mass)/3);
            const double progress=double(t*updates+u+1)/(updates*horizon);
            const double eta=cfg[0]*(progress<cfg[5] ? progress/cfg[5] :
                 0.55+0.45*std::cos(3.141592653589793*(progress-cfg[5])/(1-cfg[5])));
            for (int j=0; j<p; ++j) {
                const bool bias=(j>=d*width && j<off) || j==p-1;
                w[p+j]=cfg[1]*w[p+j]+grad[j]/norm+(bias ? 0 : cfg[2]*w[j]);
                w[j]-=eta*w[p+j];
            }
        }
        if (!last_only || t+1==until) {
            const auto middle=clock::now();
            double err=0;
            for (int j=0; j<nv; ++j)
                err+=absolute_error(v+j*d,d,w,z[j],cfg[4],0,nullptr,nullptr);
            if (!std::isfinite(err)) return 2;
            scores[last_only?0:t-first]=-err/nv;
            scoring+=std::chrono::duration_cast<ns>(clock::now()-middle);
        }
    }
    const int length=last_only?1:until-first;
    scores[length]=(std::chrono::duration_cast<ns>(clock::now()-start)-scoring).count();
    scores[length+1]=scoring.count();
    return 0;
}
