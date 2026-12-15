# Recover unpublished stop times for unfinished carriers only. No weighting-potential
# projection, field solve, change to the drift cap or simulated terminal contact.
include(joinpath(@__DIR__, "..", "simulation", "gegi_response.jl"))
using Serialization, LinearAlgebra, Unitful
const G = GeGIResponse
const SSD = G.SSD

function terminal_time(sim, field, cfg, item)
    T = SSD.get_precision_type(sim)
    pos = SSD.CartesianPoint{T}((T.(item["position_mm"])./T(1000))...)
    event = SSD.Event([pos], [item["energy_keV"]*u"keV"])
    stored = item["endpoint"]
    carrier = stored["species"] == "electron" ? SSD.Electron : SSD.Hole
    path = Matrix{SSD.CartesianPoint{T}}(undef, 1, cfg.max_steps)
    times = Vector{T}(undef, cfg.max_steps)
    dt = T(SSD.to_internal_units(cfg.dt*u"ns"))
    charges = Vector{T}(event.energies[1] ./ SSD.to_internal_units(sim.detector.semiconductor.material.E_ionisation))
    n = SSD._drift_charge!(path, times, sim.detector, sim.point_types, sim.point_types.grid,
        event.locations[1], carrier == SSD.Electron ? -charges : charges, dt, field, carrier;
        diffusion=false, self_repulsion=false, end_drift_when_no_field=true, geometry_check=true, verbose=false)
    p = path[1,n]
    xyz = Float64[p.x,p.y,p.z].*1000
    contacts = [c.id for c in sim.detector.contacts if p in c.geometry]
    G.check(n == stored["samples"] && xyz == stored["position_mm"] && isempty(contacts) &&
        (p in sim.detector.semiconductor) == stored["inside_semiconductor"] &&
        (n >= cfg.max_steps) == stored["step_limit_reached"], "Changed unresolved carrier endpoint")
    G.check(times[1] == 0 && all(isfinite, times[1:n]) && all(diff(times[1:n]) .>= 0),
            "Invalid saved-path time order")
    # The signal grid is regular even when individual surface steps are shortened.
    # Keep only native knots strictly before the actual final path time.
    last_index = max(0, searchsortedfirst(range(zero(T); step=dt, length=cfg.max_steps),times[n])-2)
    Dict("step"=>item["step"],"species"=>stored["species"],"raw_row_index"=>item["raw_row_index"],
         "end_ns"=>times[n]*1e9,"last_knot"=>last_index)
end

function main(path)
    data = G.E.readjson(path)
    req = G.E.readjson(G.pinned_input(data["request"],"ref","sha256"))
    cfg = G.numerics(req)
    G.check(cfg.analytic_boundary && req["numerics"]["field_policy"] == "reuse-only" &&
            req["numerics"]["cached_drift_precision_bits"] == 64, "Require the original drift configuration")
    BLAS.set_num_threads(1)
    sim = G.promote_cached_drift(deserialize(G.pinned_input(req["field_cache"],"ref","sha256")))
    GC.gc()
    field = SSD.interpolated_vectorfield(sim.electric_field)
    G.NativeBoundaryGuard.install!(; analytic_semiconductor=true)
    for (i,group) in enumerate(data["groups"])
        target = joinpath(dirname(path), "clock-$(i).json")
        isfile(target) && continue
        rows = [Base.invokelatest(terminal_time,sim,field,cfg,r) for r in group["carriers"]]
        G.save(target, Dict("plan_sha256"=>G.hashfile(path),"worker_sha256"=>G.hashfile(@__FILE__),
               "index"=>i,"times"=>rows))
        println("Recovered ", length(rows), " clocks for group ", i)
        flush(stdout)
    end
end

main(only(ARGS))
