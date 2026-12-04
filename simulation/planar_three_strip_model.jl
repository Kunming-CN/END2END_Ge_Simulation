"""Owner-defined PLANAR3 geometry and explicit-input SSD model construction.

The measured top pattern can be inspected before any operating parameters are
known. No Li thickness, impurity, bias, surface charge or mobility is inferred
from the fabrication description. Canonical catalog snapshots are not modified.
"""
module PlanarThreeStripModel

using JSON, SHA, SolidStateDetectors
const SSD = SolidStateDetectors
const SPEC_PATH = joinpath(@__DIR__, "planar_three_strip_geometry.json")

load_spec(path=SPEC_PATH) = JSON.parsefile(path)
box(widths, origin) = Dict{String,Any}("box" => Dict("widths" => collect(widths), "origin" => collect(origin)))
unite(parts) = length(parts) == 1 ? only(parts) : Dict{String,Any}("union" => parts)

function dimensions(spec=load_spec())
    w, l, h = Float64.((spec["top_width_x_mm"], spec["top_length_y_mm"], spec["height_mm"]))
    margin, gr = Float64.((spec["outer_unmetalized_margin_mm"], spec["guard_ring_width_mm"]))
    sw, gap, sl = Float64.((spec["strip_width_mm"], spec["strip_gap_mm"], spec["strip_length_mm"]))
    spec["strip_count"] == 3 || throw(ArgumentError("PLANAR3 requires three strips."))
    all(>(0), (w, l, h, margin, gr, sw, gap, sl)) || throw(ArgumentError("Detector dimensions must be positive."))
    outer_x, outer_y = w-2margin, l-2margin
    inner_x, inner_y = outer_x-2gr, outer_y-2gr
    side_gap = (inner_x - (3sw+2gap))/2
    isapprox(side_gap, spec["guard_to_outer_strip_gap_mm"]; atol=1e-12, rtol=0) ||
        throw(ArgumentError("Across-strip dimensions do not close to the declared crystal width."))
    end_gap = (inner_y-sl)/2
    end_gap > 0 || throw(ArgumentError("Strip ends must lie inside the guard ring."))
    (; w, l, h, margin, gr, sw, gap, sl, outer_x, outer_y, inner_x, inner_y, side_gap, end_gap)
end

"""Four nonoverlapping rectangles forming a rectangular ring on a z plane."""
function rectangular_ring(outer_x, outer_y, width, z; height=0.0)
    inner_x = outer_x-2width
    unite([
        box((width, outer_y, height), (-(outer_x-width)/2, 0.0, z)),
        box((width, outer_y, height), ( (outer_x-width)/2, 0.0, z)),
        box((inner_x, width, height), (0.0, -(outer_y-width)/2, z)),
        box((inner_x, width, height), (0.0,  (outer_y-width)/2, z)),
    ])
end

function bottom_dimensions(spec=load_spec())
    d = dimensions(spec)
    b = spec["bottom"]
    b["layout"] == "full_perimeter_wing_and_groove" || throw(ArgumentError("Specify the PLANAR3 bottom layout."))
    wing, groove = Float64.((b["wing_width_mm"], b["groove_width_mm"]))
    floor, wingtop = Float64.((b["groove_floor_height_mm"], b["wing_height_mm"]))
    0 < floor < wingtop < d.h || throw(ArgumentError("Bottom, groove floor, wing top and crystal top must be ordered."))
    (; outer_x=d.w+2(groove+wing), outer_y=d.l+2(groove+wing), wing, groove, floor, wingtop)
end

"""Central tower, continuous bottom base and four perimeter wings as box unions."""
function semiconductor_geometry(spec=load_spec())
    d, b = dimensions(spec), bottom_dimensions(spec)
    rim = rectangular_ring(b.outer_x, b.outer_y, b.wing, (b.floor+b.wingtop)/2; height=b.wingtop-b.floor)
    unite(vcat([
        box((b.outer_x, b.outer_y, b.floor), (0.0, 0.0, b.floor/2)),
        box((d.w, d.l, d.h-b.floor), (0.0, 0.0, (d.h+b.floor)/2)),
    ], rim["union"]))
end

function bottom_contact_geometry(spec=load_spec())
    b = bottom_dimensions(spec)
    box((b.outer_x, b.outer_y, 0.0), (0.0, 0.0, 0.0))
end

"""Nominal uniform p-type bulk inferred from a one-dimensional planar slab."""
function depletion_density(spec=load_spec())
    relative_permittivity = SSD.material_properties[:HPGe].ϵ_r
    epsilon0, charge = SSD.ϵ0, SSD.elementary_charge
    voltage, distance_m = spec["reported_depletion_voltage_V"], spec["height_mm"]*1e-3
    density_cm3 = 2epsilon0*relative_permittivity*voltage/(charge*distance_m^2)/1e6
    Dict("net_impurity_cm3"=>-density_cm3, "acceptor_magnitude_cm3"=>density_cm3,
        "relative_permittivity"=>relative_permittivity, "vacuum_permittivity_F_m"=>epsilon0,
        "elementary_charge_C"=>charge, "depletion_voltage_V"=>voltage,
        "planar_thickness_mm"=>spec["height_mm"], "inference"=>spec["bulk_impurity_inference"])
end

function nominal_physics(spec=load_spec())
    p = deepcopy(spec["physical_inputs"])
    p["net_impurity_cm3"] === nothing && (p["net_impurity_cm3"] = depletion_density(spec)["net_impurity_cm3"])
    p
end

"""Top contact geometry in the original, stable left/center/right/GR ID order."""
function top_contacts(spec=load_spec())
    d = dimensions(spec)
    ids = spec["contact_ids"]
    contacts = [Dict{String,Any}(
        "id" => ids[key], "name" => name,
        "geometry" => box((d.sw, d.sl, 0.0), (x, 0.0, d.h)))
        for (key, name, x) in (("left_strip", "Strip_L", -d.sw-d.gap),
                               ("center_strip", "Strip_C", 0.0),
                               ("right_strip", "Strip_R", d.sw+d.gap))]
    push!(contacts, Dict{String,Any}("id" => ids["guard_ring"], "name" => "GR",
        "geometry" => rectangular_ring(d.outer_x, d.outer_y, d.gr, d.h)))
    contacts
end

"""Nominal complete geometry, dimensions and declared physical assumptions.

Constructs metadata only; it does not solve fields, drift charges or determine
a measured Li thickness or charge-collection efficiency.
"""
function geometry_description(spec=load_spec())
    d = dimensions(spec)
    Dict{String,Any}(
        "schema_version" => 1, "model_id" => spec["model_id"], "units" => "mm",
        "coordinate_convention" => spec["coordinate_convention"],
        "top_face_bounds_mm" => [-d.w/2, d.w/2, -d.l/2, d.l/2, d.h, d.h],
        "top_contacts" => top_contacts(spec),
        "derived_dimensions_mm" => Dict("strip_pitch"=>d.sw+d.gap,
            "strip_centers_x"=>[-d.sw-d.gap, 0.0, d.sw+d.gap],
            "guard_outer_width_x"=>d.outer_x, "guard_outer_length_y"=>d.outer_y,
            "guard_inner_width_x"=>d.inner_x, "guard_inner_length_y"=>d.inner_y,
            "guard_to_strip_side_gap"=>d.side_gap, "guard_to_strip_end_gap"=>d.end_gap),
        "semiconductor_geometry" => semiconductor_geometry(spec),
        "bottom_contact_geometry" => bottom_contact_geometry(spec),
        "bounds_mm" => geometry_bounds(semiconductor_geometry(spec)),
        "bottom" => deepcopy(spec["bottom"]), "fabrication" => deepcopy(spec["fabrication"]),
        "bulk_impurity_estimate" => depletion_density(spec),
        "model_assumptions" => deepcopy(spec["model_assumptions"]),
        "status" => "nominal_geometry_defined")
end

"""Construct standard SSD input after the crystal/bottom geometry is specified.

`semiconductor_geometry` and `bottom_contact_geometry` are standard SSD CSG
dictionaries, in mm. `bounds_mm` is [xmin,xmax,ymin,ymax,zmin,zmax].
`physics` supplies temperature_K, signed p-type net_impurity_cm3, all five signed
contact_potentials_V, and an explicit charge_drift_model dictionary. The latter
may be an established SSD model, but is never selected silently here.

The native PtypePNjunction impurity model uses the owner's Li anneal process
and contact 5, without assigning a measured Li/dead-layer thickness. a-Ge
surface trapping/charge is not implemented by this construction.
"""
function model_document(spec, physics;
        semiconductor_geometry=PlanarThreeStripModel.semiconductor_geometry(spec),
        bottom_contact_geometry=PlanarThreeStripModel.bottom_contact_geometry(spec),
        bounds_mm=geometry_bounds(semiconductor_geometry),
        grid_padding_mm=2.0, charge_trapping_model=nothing)
    d = dimensions(spec)
    temperature = physics["temperature_K"]
    impurity = physics["net_impurity_cm3"]
    potentials = physics["contact_potentials_V"]
    drift = physics["charge_drift_model"]
    temperature isa Real && isfinite(temperature) && temperature > 0 ||
        throw(ArgumentError("Supply a positive operating temperature_K."))
    impurity isa Real && isfinite(impurity) && impurity < 0 ||
        throw(ArgumentError("The Li PtypePNjunction model requires a negative p-type net_impurity_cm3."))
    drift isa AbstractDict || throw(ArgumentError("Supply an explicit SSD charge_drift_model dictionary."))
    get(drift, "model", nothing) == "InactiveLayerChargeDriftModel" && !haskey(drift, "neutral_impurity_density") &&
        throw(ArgumentError("InactiveLayerChargeDriftModel requires explicit neutral_impurity_density for PLANAR3."))
    grid_padding_mm > 0 || throw(ArgumentError("grid_padding_mm must be positive."))
    length(bounds_mm) == 6 && all(isfinite, bounds_mm) || throw(ArgumentError("Supply six finite bounds_mm values."))
    contacts = top_contacts(spec)
    push!(contacts, Dict{String,Any}("id"=>spec["contact_ids"]["bottom"], "name"=>"Li_bottom", "geometry"=>deepcopy(bottom_contact_geometry)))
    for c in contacts
        v = get(potentials, string(c["id"]), nothing)
        v isa Real && isfinite(v) || throw(ArgumentError("Supply signed potential for contact $(c["id"])."))
        c["material"] = "HPGe"
        c["potential"] = v
    end
    axes = Dict(axis=>Dict("from"=>bounds_mm[2i-1]-grid_padding_mm,
                          "to"=>bounds_mm[2i]+grid_padding_mm,
                          "boundaries"=>"inf") for (i,axis) in enumerate(("x", "y", "z")))
    fabrication = spec["fabrication"]
    semiconductor = Dict{String,Any}(
        "material"=>"HPGe", "temperature"=>temperature,
        "impurity_density"=>Dict("name"=>"PtypePNjunction",
            "lithium_annealing_temperature"=>string(fabrication["lithium_process_temperature_C"]+273.15)*"K",
            "lithium_annealing_time"=>string(fabrication["lithium_process_duration_min"])*"minute",
            "doped_contact_id"=>spec["contact_ids"]["bottom"],
            "bulk_impurity_density"=>Dict("name"=>"constant", "value"=>string(impurity)*"cm^-3")),
        "charge_drift_model"=>deepcopy(drift), "geometry"=>deepcopy(semiconductor_geometry))
    charge_trapping_model !== nothing && (semiconductor["charge_trapping_model"] = deepcopy(charge_trapping_model))
    Dict{String,Any}(
        "name"=>spec["model_id"],
        "units"=>Dict("length"=>"mm", "angle"=>"deg", "potential"=>"V", "temperature"=>"K"),
        "grid"=>Dict("coordinates"=>"cartesian", "axes"=>axes), "medium"=>"vacuum",
        "detectors"=>[Dict("semiconductor"=>semiconductor, "contacts"=>contacts)])
end

function model_document(spec=load_spec();
        temperature_K=nominal_physics(spec)["temperature_K"],
        net_impurity_cm3=nominal_physics(spec)["net_impurity_cm3"],
        contact_potentials_V=nominal_physics(spec)["contact_potentials_V"],
        charge_drift_model=nominal_physics(spec)["charge_drift_model"], kwargs...)
    physics = Dict("temperature_K"=>temperature_K, "net_impurity_cm3"=>net_impurity_cm3,
        "contact_potentials_V"=>contact_potentials_V, "charge_drift_model"=>charge_drift_model)
    model_document(spec, physics; kwargs...)
end

simulation(spec, physics; kwargs...) = SSD.Simulation{Float64}(model_document(spec, physics; kwargs...))
simulation(spec=load_spec(); kwargs...) = SSD.Simulation{Float64}(model_document(spec; kwargs...))

"""Bounds for this model's portable box/union CSG representation."""
function geometry_bounds(geometry)
    if haskey(geometry, "box")
        b = geometry["box"]
        w, o = b["widths"], b["origin"]
        return [value for i in 1:3 for value in (o[i]-w[i]/2, o[i]+w[i]/2)]
    end
    haskey(geometry, "union") || throw(ArgumentError("PLANAR3 catalog geometry must use box/union primitives."))
    bounds = geometry_bounds.(geometry["union"])
    [isodd(i) ? minimum(b[i] for b in bounds) : maximum(b[i] for b in bounds) for i in 1:6]
end

"""Build the new catalog entry after writing the fully specified model YAML.

This returns one entry; the caller owns catalog registration. No existing
catalog entries, snapshots or hashes are rewritten here. The center strip is
the default readout for the common transport/readout workflow.
"""
function catalog_entry(document, model_path; source, assumptions,
        status="owner-defined nominal planar scenario; physical validation unresolved",
        sources=[source], dependencies=String[], display_spacing_mm=0.25)
    detector = only(document["detectors"])
    model_root = normpath(abspath(joinpath(@__DIR__, "..", "models")))
    model_path = normpath(abspath(model_path))
    Dict{String,Any}(
        "id"=>document["name"], "group"=>"owner_defined", "status"=>status,
        "assumptions"=>assumptions,
        "bounds_mm"=>geometry_bounds(detector["semiconductor"]["geometry"]),
        "model_sha256"=>bytes2hex(sha256(read(model_path))),
        "coordinate_system"=>"cartesian",
        "contacts"=>[Dict("id"=>c["id"], "name"=>c["name"], "potential_V"=>c["potential"],
            "bounds_mm"=>geometry_bounds(c["geometry"])) for c in detector["contacts"]],
        "readout_contact_id"=>2, "display_spacing_mm"=>display_spacing_mm,
        "model"=>replace(relpath(model_path, model_root), '\\'=>'/'),
        "source"=>source, "dependencies"=>dependencies, "sources"=>sources)
end

function write_model(path, document)
    SSD.YAML.write_file(path, document)
    path
end

end # module
