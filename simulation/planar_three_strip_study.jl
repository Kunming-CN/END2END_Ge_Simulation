#= Native SSD field, drift and signed-channel study of the declared planar detector.

Physical inputs have no defaults. Rendering is a separate saved-data operation:
  julia --startup-file=no --threads=2 --project=simulation simulation/planar_three_strip_study.jl --config INPUT.json --output .local/planar-three-strip-v1/STUDY
  python tools/planar_three_strip_report.py --study .local/planar-three-strip-v1/STUDY
An interrupted study can continue with --resume STUDY. Existing fields and completed
deposit cases are reused; this never starts radiation transport or electronics.
=#
include("run.jl")
include("planar_three_strip_model.jl")
module PlanarThreeStripStudy
using ..SSDQuickstart, ..PlanarThreeStripModel
using Dates, JSON, SHA, Serialization, Unitful
const Q=SSDQuickstart
const M=PlanarThreeStripModel
const SSD=Q.SSD
const ROOT=Q.ROOT
const CHANNELS=Dict(1=>"left_strip",2=>"center_strip",3=>"right_strip",4=>"guard_ring",5=>"back_contact")
const HELP="""
planar_three_strip_study.jl --config INPUT.json --output NEW_DIRECTORY [--native-preparation preparation.json]
planar_three_strip_study.jl --resume EXISTING_STUDY
Required config: model_file OR model_inputs; deposits (id, position_mm, energy_keV).
model_inputs are explicit physical arguments of PlanarThreeStripModel.model_document.
Optional numerics: dt_ns=1, max_steps=20000, min_grid_mm=0.25,
max_grid_mm=1, max_iterations=50000, threads=min(2, Julia threads).
Optional slice_planes: [{axis: y, position_mm: 0}, ...].
All five electrode weighting potentials and signed induced signals are retained.
The center-strip and four-channel readout choices share one electrostatic solution.
"""
save(path,value)=Q.save_json(path,value)
hashfile(path)=Q.sha256file(path)
function options(args)
    args==["--help"] && return (action=:help,)
    length(args)==2 && args[1]=="--resume" && return (action=:resume,output=abspath(args[2]))
    length(args) in (4,6) && args[1]=="--config" && args[3]=="--output" || error(HELP)
    length(args)==6 && args[5]!="--native-preparation" && error(HELP)
    (action=:new,input=abspath(args[2]),output=abspath(args[4]),
        preparation=length(args)==6 ? abspath(args[6]) : nothing)
end
function numerics(request)
    n=get(request,"numerics",Dict())
    cfg=(contact=2,dt=Float64(get(n,"dt_ns",1)),max_steps=Int(get(n,"max_steps",20000)),
        min_grid=Float64(get(n,"min_grid_mm",0.25)),max_grid=Float64(get(n,"max_grid_mm",1)),
        max_iterations=Int(get(n,"max_iterations",50000)),threads=Int(get(n,"threads",min(2,Threads.nthreads()))))
    all(isfinite,(cfg.dt,cfg.min_grid,cfg.max_grid)) && cfg.dt>0 &&
        0<cfg.min_grid<=cfg.max_grid && cfg.max_steps>=2 && cfg.max_iterations>0 &&
        1<=cfg.threads<=Threads.nthreads() || error("Invalid numerical settings or unavailable Julia thread count")
    cfg
end
function source_pins()
    Dict(name=>hashfile(joinpath(@__DIR__,name)) for name in
        ("planar_three_strip_model.jl","planar_three_strip_study.jl","run.jl"))
end
function resolve_model(request)
    specpath=get(request,"geometry_spec",nothing)
    spec=isnothing(specpath) ? M.load_spec() : M.load_spec(abspath(specpath))
    if haskey(request,"model_file")
        model=SSD.parse_config_file(abspath(request["model_file"]))
    else
        inputs=Dict(Symbol(k)=>v for (k,v) in request["model_inputs"])
        model=M.model_document(spec;inputs...)
    end
    spec,model
end
function declared_document(config)
    document=deepcopy(config)
    # SSD injects the resolved Li contact geometry object into its configuration.
    # It is derived from doped_contact_id, not a separate serialized input.
    for detector in document["detectors"]
        semiconductor=detector["semiconductor"]
        impurity=get(semiconductor,"impurity_density",Dict())
        haskey(impurity,"doped_contact_id") && pop!(impurity,"contact_with_lithium_doped",nothing)
        surface=get(get(semiconductor,"charge_drift_model",Dict()),"surface_impurity_density",Dict())
        haskey(surface,"doped_contact_id") && pop!(surface,"contact_with_lithium_doped",nothing)
    end
    document
end
function prepared_fields(path,model,environment)
    prep=JSON.parsefile(path)
    prep["status"]=="complete" && prep["kind"]=="batch_native_preparation_v1" || error("Native preparation is not complete")
    prep["environment"]==environment || error("Native preparation uses a different Julia/SSD environment")
    statepath=abspath(joinpath(ROOT,prep["state_ref"]))
    dirname(statepath)==dirname(path) && Q.childof(statepath,joinpath(ROOT,".local")) || error("Native state is outside its local preparation")
    hashfile(statepath)==prep["state_sha256"] || error("Native preparation state changed")
    state=deserialize(statepath)
    declared_document(state.sim.config_dict)==model || error("Native preparation belongs to a different physical model")
    ids=[c.id for c in state.sim.detector.contacts if !ismissing(state.sim.weighting_potentials[c.id])]
    isempty(ids) && error("Native preparation contains no solved weighting potential")
    provenance=Dict("preparation_ref"=>replace(relpath(path,ROOT),'\\'=>'/'),
        "preparation_sha256"=>hashfile(path),"state_sha256"=>prep["state_sha256"],
        "original_field_fingerprint"=>prep["field_fingerprint"],"reused_contact_ids"=>ids,
        "electric_solution_reused"=>true,"source_preparation_modified"=>false)
    state.sim,ids,provenance
end
function validate_deposits(request,sim)
    deposits=request["deposits"]
    !isempty(deposits) || error("Declare at least one physical starting point")
    ids=[d["id"] for d in deposits]
    length(unique(ids))==length(ids) || error("Deposit IDs must be unique")
    for d in deposits
        xyz=Float64.(d["position_mm"]); energy=Float64(d["energy_keV"])
        length(xyz)==3 && all(isfinite,xyz) && isfinite(energy) && energy>0 || error("Invalid deposit $(d["id"])")
        point=SSD.CartesianPoint{Float64}((xyz./1000)...)
        point in sim.detector.semiconductor || error("Deposit $(d["id"]) is outside semiconductor")
        any(c->point in c.geometry,sim.detector.contacts) && error("Deposit $(d["id"]) starts on a contact")
    end
end
function checkpoint(out,sim,report)
    # This is the current resumable state; the separate request and failure files
    # retain the scientific input and the reason for any interrupted stage.
    serialize(joinpath(out,"native-fields.jls"),sim)
    report["field_state_sha256"]=hashfile(joinpath(out,"native-fields.jls"))
    save(joinpath(out,"study.json"),report)
end
function solve_remaining!(out,sim,cfg,report)
    done=report["solved_contact_ids"]
    if isempty(done)
        println("Solve native electric field and contact",cfg.contact," weighting potential"); flush(stdout)
        solver,timings=Q.solve_fields!(sim,cfg,Q.prepare_backend("cpu"))
        report["solver"]=solver;report["field_timings"]=timings
        push!(done,cfg.contact);checkpoint(out,sim,report)
    end
    common=(device_array_type=Array,use_nthreads=cfg.threads,depletion_handling=true,
        n_iterations_between_checks=250,verbose=false)
    options=(common...,convergence_limit=1e-6,refinement_limits=[0.2,0.1,0.05],
        min_tick_distance=cfg.min_grid*u"mm",max_tick_distance=cfg.max_grid*u"mm",max_n_iterations=cfg.max_iterations)
    weighting=get!(report,"additional_weighting_solves",Dict{String,Any}())
    for id in 1:5
        id in done && continue
        println("Solve native weighting potential for contact",id);flush(stdout)
        started=time()
        SSD.calculate_weighting_potential!(sim,id;options...)
        update=SSD.update_till_convergence!(sim,SSD.WeightingPotential,id,1e-6;
            common...,max_n_iterations=3000)
        isfinite(update) && update<=1e-6 || error("Contact$id weighting iteration tolerance not reached: $update")
        weighting[string(id)]=Dict("last_update"=>Float64(update),"grid_shape"=>collect(size(sim.weighting_potentials[id].data)),
            "seconds"=>time()-started,"iteration_tolerance"=>1e-6)
        push!(done,id);checkpoint(out,sim,report)
    end
end
function scalar_slice(field,axis,position_mm,sim;transform=identity,unit="dimensionless")
    fixed=findfirst(==(axis),("x","y","z"))
    isnothing(fixed) && error("Slice axis must be x, y or z")
    ticks=[1000 .* Float64.(collect(a)) for a in field.grid.axes]
    idx=argmin(abs.(ticks[fixed].-position_mm))
    varying=[a for a in 1:3 if a!=fixed]
    values=Any[];inside=Any[]
    for j in eachindex(ticks[varying[2]])
        row=Any[];mask=Bool[]
        for i in eachindex(ticks[varying[1]])
            indices=ones(Int,3);indices[fixed]=idx;indices[varying[1]]=i;indices[varying[2]]=j
            p=SSD.CartesianPoint{Float64}((ticks[a][indices[a]]/1000 for a in 1:3)...)
            push!(row,transform(field.data[indices...]))
            push!(mask,p in sim.detector.semiconductor)
        end
        push!(values,row);push!(inside,mask)
    end
    Dict("fixed_axis"=>axis,"requested_position_mm"=>position_mm,"actual_position_mm"=>ticks[fixed][idx],
        "horizontal_axis"=>("x","y","z")[varying[1]],"vertical_axis"=>("x","y","z")[varying[2]],
        "horizontal_mm"=>ticks[varying[1]],"vertical_mm"=>ticks[varying[2]],"values"=>values,
        "inside_semiconductor"=>inside,"unit"=>unit)
end
function export_maps(out,sim,request)
    planes=get(request,"slice_planes",[Dict("axis"=>"y","position_mm"=>0),Dict("axis"=>"x","position_mm"=>0),
        Dict("axis"=>"z","position_mm"=>4.05),Dict("axis"=>"z","position_mm"=>8.05)])
    maps=Any[]
    for (pnum,p) in enumerate(planes)
        axis=p["axis"];pos=Float64(p["position_mm"])
        fields=Dict{String,Any}()
        fields["potential_V"]=scalar_slice(sim.electric_potential,axis,pos,sim;unit="V")
        fields["field_magnitude_V_per_cm"]=scalar_slice(sim.electric_field,axis,pos,sim;
            transform=v->sqrt(sum(abs2,v))/100,unit="V/cm")
        for (component,name) in enumerate(("x","y","z"))
            fields["field_$(name)_V_per_cm"]=scalar_slice(sim.electric_field,axis,pos,sim;
                transform=v->v[component]/100,unit="V/cm")
        end
        fields["point_type_bits"]=scalar_slice(sim.point_types,axis,pos,sim;transform=Int,unit="SSD bit mask")
        fields["undepleted_native_flag"]=scalar_slice(sim.point_types,axis,pos,sim;
            transform=b->Int((b & SSD.undepleted_bit)>0),unit="0 depleted / 1 undepleted (inside semiconductor only)")
        fields["impurity_scale"]=scalar_slice(sim.imp_scale,axis,pos,sim)
        # The declared density is evaluated by SSD at the same native potential-grid
        # positions. q_eff_imp is deliberately not mislabeled as a number density.
        impurity=scalar_slice(sim.electric_potential,axis,pos,sim;transform=v->0.0,unit="cm^-3, signed net impurity")
        f=findfirst(==(axis),("x","y","z"));vary=[i for i in 1:3 if i!=f]
        for j in eachindex(impurity["vertical_mm"]),i in eachindex(impurity["horizontal_mm"])
            xyz=zeros(3);xyz[f]=impurity["actual_position_mm"];xyz[vary[1]]=impurity["horizontal_mm"][i];xyz[vary[2]]=impurity["vertical_mm"][j]
            point=SSD.CartesianPoint{Float64}((xyz./1000)...)
            impurity["values"][j][i]=SSD.get_impurity_density(sim.detector.semiconductor.impurity_density_model,point)/1e6
        end
        fields["net_impurity_cm3"]=impurity
        for id in 1:5
            fields["weighting_$id"]=scalar_slice(sim.weighting_potentials[id],axis,pos,sim)
        end
        push!(maps,Dict("slice_id"=>pnum,"fields"=>fields))
    end
    save(joinpath(out,"field-maps.json"),Dict("schema_version"=>1,"sampling"=>"Native SSD Cartesian grid, nearest native plane; no interpolated heatmap samples", "slices"=>maps))
end
function drift_case(deposit,sim,cfg)
    point=SSD.CartesianPoint{Float64}((Float64.(deposit["position_mm"])./1000)...)
    energy=Float64(deposit["energy_keV"])
    event=SSD.Event([point],[energy*u"keV"])
    SSD.drift_charges!(event,sim;Δt=cfg.dt*u"ns",max_nsteps=cfg.max_steps,geometry_check=true,
        diffusion=false,self_repulsion=false,verbose=false)
    ionisation=Float64(ustrip(u"eV",sim.detector.semiconductor.material.E_ionisation))
    channels=Any[]
    for id in 1:5
        SSD.get_signal!(event,sim,id;Δt=cfg.dt*u"ns",signal_unit=u"keV")
        waveform=event.waveforms[id]
        times=Float64.(ustrip.(u"ns",waveform.time))
        q=Float64.(ustrip.(u"keV",waveform.signal))
        charge=q.*(1000*1.602176634e-19*1e15/ionisation)
        all(isfinite,q) && length(times)==length(q) || error("Nonfinite or malformed native signal for contact$id")
        push!(channels,Dict("contact_id"=>id,"name"=>CHANNELS[id],"time_ns"=>times,
            "signed_induced_keV"=>q,"signed_charge_fC"=>charge,"signed_charge_fraction"=>q./energy,
            "current_interval_start_ns"=>times[1:end-1],"current_interval_end_ns"=>times[2:end],
            "current_nA"=>1000 .* diff(charge)./diff(times),"final_signed_fraction"=>last(q)/energy))
    end
    paths=Any[]
    for (index,drift) in enumerate(event.drift_paths)
        for (species,path,times) in (("electron",drift.e_path,drift.timestamps_e),("hole",drift.h_path,drift.timestamps_h))
            push!(paths,Dict("deposit_index"=>index,"species"=>species,"time_ns"=>Float64.(times).*1e9,
                "xyz_mm"=>[Float64[p.x,p.y,p.z].*1000 for p in path]))
        end
    end
    Dict("id"=>deposit["id"],"position_mm"=>deposit["position_mm"],"deposited_energy_keV"=>energy,
        "paths"=>paths,"channels"=>channels,"endpoints"=>Q.endpoint_report(event,sim,cfg),
        "ionisation_energy_eV"=>ionisation,"status"=>"native_completed")
end
function main(args=ARGS)
    opt=options(args);opt.action==:help && return print(HELP)
    env=Q.environment("cpu")
    out=opt.output
    if opt.action==:new
        request=JSON.parsefile(opt.input);cfg=numerics(request)
        spec,model=resolve_model(request)
        reused=isnothing(opt.preparation) ? nothing : prepared_fields(opt.preparation,model,env)
        sim=isnothing(reused) ? SSD.Simulation{Float64}(deepcopy(model)) : reused[1]
        validate_deposits(request,sim)
        out=Q.reserve_output(out)
        cp(opt.input,joinpath(out,"request.json"))
        save(joinpath(out,"resolved-model.json"),model)
        save(joinpath(out,"geometry.json"),M.geometry_description(spec))
        report=Dict{String,Any}("schema_version"=>1,"status"=>"running","started_utc"=>string(now(UTC)),
            "environment"=>env,"source_code_sha256"=>source_pins(),"input_sha256"=>hashfile(joinpath(out,"request.json")),
            "resolved_model_sha256"=>hashfile(joinpath(out,"resolved-model.json")),"solved_contact_ids"=>Int[],
            "completed_deposit_ids"=>Any[],"cases"=>Any[],"numerics"=>Dict(string(k)=>v for (k,v) in pairs(cfg)),
            "random_seed"=>"not applicable: deterministic point deposits; no random draws",
            "diffusion"=>false,"self_repulsion"=>false,"geometry_sha256"=>hashfile(joinpath(out,"geometry.json")),
            "readout_comparisons"=>Dict("center_only_contact_ids"=>[2],"four_readout_contact_ids"=>[1,2,3,4],
                "shared_physics"=>"All strip and guard channels have the declared DC contact potentials; virtual-ground readout changes observation only. All five signed native electrode signals are retained before channel selection."),
            "assumptions"=>["Deterministic isolated deposits, no diffusion, self-repulsion, Fano noise or electronics.",
                "Finite grid and carrier step budget are explicit numerical approximations; endpoints retain incomplete collection.",
                "Charge equivalent keV is an induced signal, not calibrated reconstructed energy.",
                "Native depletion flags describe the declared SSD model; no experimental or grid-convergence claim."])
        report["physical_model_assumptions"]=get(M.geometry_description(spec),"model_assumptions",Any[])
        haskey(request,"model_file") && (report["declared_model_file_sha256"]=hashfile(abspath(request["model_file"])))
        save(joinpath(out,"study.json"),report)
        if !isnothing(reused)
            report["solved_contact_ids"]=reused[2];report["native_preparation_reuse"]=reused[3]
            checkpoint(out,sim,report)
        end
    else
        Q.childof(out,joinpath(ROOT,".local")) || error("Resume directory must be under project .local")
        request=JSON.parsefile(joinpath(out,"request.json"));cfg=numerics(request)
        report=JSON.parsefile(joinpath(out,"study.json"))
        report["input_sha256"]==hashfile(joinpath(out,"request.json")) || error("Saved study request changed")
        report["source_code_sha256"]==source_pins() || error("Producer changed; retain this study and declare a separate calculation")
        modelpath=joinpath(out,"resolved-model.json")
        hashfile(modelpath)==report["resolved_model_sha256"] || error("Resolved model changed")
        if isempty(report["solved_contact_ids"])
            sim=SSD.Simulation{Float64}(JSON.parsefile(modelpath))
        else
            hashfile(joinpath(out,"native-fields.jls"))==report["field_state_sha256"] || error("Saved native state changed")
            sim=deserialize(joinpath(out,"native-fields.jls"))
            declared_document(sim.config_dict)==JSON.parsefile(modelpath) || error("Saved fields belong to a different model")
        end
        validate_deposits(request,sim)
    end
    try
        report["status"]="running";save(joinpath(out,"study.json"),report)
        solve_remaining!(out,sim,cfg,report)
        export_maps(out,sim,request)
        for deposit in request["deposits"]
            deposit["id"] in report["completed_deposit_ids"] && continue
            println("Native drift and signed signals for deposit ",deposit["id"]);flush(stdout)
            push!(report["cases"],drift_case(deposit,sim,cfg))
            push!(report["completed_deposit_ids"],deposit["id"])
            save(joinpath(out,"study.json"),report)
        end
        report["status"]="completed";report["completed_utc"]=string(now(UTC))
        save(joinpath(out,"study.json"),report)
        println("Saved native study: ",out)
    catch err
        report["status"]="failed";report["failure"]=sprint(showerror,err)
        save(joinpath(out,"study.json"),report)
        # Never replace a prior unique failure when resuming.
        n=1;while isfile(joinpath(out,"failure-$n.txt"));n+=1;end
        open(joinpath(out,"failure-$n.txt"),"w") do io
            showerror(io,err,catch_backtrace());println(io)
        end
        rethrow()
    end
end
end
if abspath(PROGRAM_FILE)==@__FILE__
    PlanarThreeStripStudy.main()
end
