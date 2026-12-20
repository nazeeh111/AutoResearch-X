// Small CPU training instrument. All trials use the same widths and work units.
// No data or objective is read from the candidate configuration.
#include <algorithm>
#include <cmath>
#include <chrono>
#include <cstdint>
#include <random>
#include <vector>

namespace {
constexpr int width = 16, batch = 32, updates = 4;
using RNG = std::minstd_rand;

inline double unit(RNG& g) {
    return double(g() - g.min()) / (double(g.max()) - g.min() + 1.0);
}

// W1, b1 and W2, b2. The last row of each matrix is the unregularized bias.
void mat(const double* x, int dim, const double* w, int out, double* y) {
    std::copy(w + dim*out, w + (dim+1)*out, y);
    for (int j = 0; j < dim; ++j)
        for (int k = 0; k < out; ++k) y[k] += x[j] * w[j*out+k];
}

double forward(const double* x, int dim, int k, const double* w, int label,
               double slope, double drop, RNG* rng, double* grad) {
    const int offset = (dim+1)*width;
    double h[width], dh[width], logit[32];
    mat(x, dim, w, width, h);
    for (int j=0; j<width; ++j) {
        double multiplier = h[j] > 0 ? 1.0 : slope;
        if (rng) multiplier *= unit(*rng) < drop ? 0.0 : 1.0/(1.0-drop);
        h[j] *= multiplier;
        dh[j] = multiplier;
    }
    mat(h,width,w+offset,k,logit);
    const double m = *std::max_element(logit,logit+k);
    double loss = m-logit[label], s=0;
    for (int c=0;c<k;++c) s += (logit[c] = std::exp(logit[c]-m));
    if (grad) {
        for (int c=0;c<k;++c) {
            logit[c] = logit[c]/s - (c==label);
            grad[offset+width*k+c] += logit[c];
        }
        for (int j=0;j<width;++j) {
            double back = 0;
            for (int c=0;c<k;++c) {
                grad[offset+j*k+c] += h[j]*logit[c];
                back += w[offset+j*k+c]*logit[c];
            }
            dh[j] *= back;
            grad[dim*width+j] += dh[j];
        }
        for (int j=0;j<dim;++j)
            for (int c=0;c<width;++c) grad[j*width+c] += x[j]*dh[c];
    }
    return loss + std::log(s);
}
} // namespace

// state stores parameters and their momentum, retained between calls.
// Use a separate stream for each quantum, so a checkpoint contains no opaque RNG state.
extern "C" int train(int dim, int k, const double* cfg, uint32_t seed,
                     const double* x, const int32_t* y, int n, double* state,
                     int first, int until, int horizon, const double* xv, const int32_t* yv,
                     int nv, bool final_only, double* scores) {
    if (k<2 || k>32 || dim<1 || n<1 || nv<1 || first<0 || first>=until || until>horizon)
        return 1;
    using clock = std::chrono::steady_clock;
    using ns = std::chrono::nanoseconds;
    const auto start = clock::now();
    ns scoring{0};
    const int offset=(dim+1)*width, p=offset+(width+1)*k;
    if (!first) {
        std::fill(state,state+2*p,0);
        RNG init(seed);
        for (int j=0;j<dim*width;++j)
            state[j]=(2*unit(init)-1)*std::sqrt(6.0/(dim+width));
        for (int j=0;j<width*k;++j)
            state[offset+j]=(2*unit(init)-1)*std::sqrt(6.0/(width+k));
    }
    std::vector<double> grad(p);
    const double lr=cfg[0], momentum=cfg[1], decay=cfg[2], drop=cfg[3],
                 slope=cfg[4], warmup=cfg[5];
    for (int t=first;t<until;++t) {
        RNG rng(seed + uint32_t(t+1)*2654435761u);
        for (int u=0;u<updates;++u) {
            std::fill(grad.begin(),grad.end(),0.0);
            for (int b=0;b<batch;++b) {
                int i=int(unit(rng)*n);
                forward(x+i*dim,dim,k,state,y[i],slope,drop,&rng,grad.data());
            }
            double mass=0;
            for (double g:grad) mass+=g*g;
            const double scale=1.0/std::max(double(batch),std::sqrt(mass)/3.0);
            const double progress=double(t*updates+u+1)/(updates*horizon);
            const double eta=lr*(progress<warmup ? progress/warmup :
                0.55+0.45*std::cos(3.141592653589793*(progress-warmup)/(1-warmup)));
            for (int j=0;j<p;++j) {
                const bool weight = j<dim*width || (j>=offset && j<offset+width*k);
                state[p+j]=momentum*state[p+j]+scale*grad[j]+(weight ? decay*state[j] : 0);
                state[j]-=eta*state[p+j];
            }
        }
        if (!final_only || t+1==until) {
            const auto middle = clock::now();
            double total=0;
            for (int i=0;i<nv;++i)
                total+=forward(xv+i*dim,dim,k,state,yv[i],slope,0,nullptr,nullptr);
            if (!std::isfinite(total)) return 2;
            scores[final_only ? 0 : t-first]=-total/nv;
            scoring += std::chrono::duration_cast<ns>(clock::now()-middle);
        }
    }
    const int count = final_only ? 1 : until-first;
    scores[count] = (std::chrono::duration_cast<ns>(clock::now()-start)-scoring).count();
    scores[count+1] = scoring.count();
    return 0;
}
