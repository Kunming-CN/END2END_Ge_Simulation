// Initialization-only coefficients for canonical GeGI materials.
#include "G4EmCalculator.hh"
#include "G4Gamma.hh"
#include "G4GenericMessenger.hh"
#include "G4LogicalVolumeStore.hh"
#include "G4Material.hh"
#include "G4RunManager.hh"
#include "G4SystemOfUnits.hh"
#include "G4Version.hh"
#include "RMGDefaultCli.hh"
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace {
class PassiveRates {
public:
  void Save(const std::string& filename) {
    auto* manager = G4RunManager::GetRunManager();
    manager->BeamOn(0); // Prepare physics tables; transport no particles.
    G4EmCalculator calculator;
    std::ifstream energies("energies-keV.txt");
    std::ofstream output(filename);
    if (!energies || !output) throw std::runtime_error("Open energy input and passive rate output");
    output << "material,energy_keV,density_g_cm3,photoelectric_per_mm,compton_per_mm,rayleigh_per_mm,pair_per_mm\n"
           << std::setprecision(17);
    double energy;
    while (energies >> energy) {
      for (const auto* name : {"outer_front", "world"
#ifdef GEGI_CHAIN_RATES_INCLUDE_GE
                              , "germanium"
#endif
                              }) {
        auto* volume = G4LogicalVolumeStore::GetInstance()->GetVolume(name);
        if (!volume) throw std::runtime_error("Missing canonical passive volume");
        auto* material = volume->GetMaterial();
        const auto expected = std::string(name) == "world" ? "G4_AIR" :
                              std::string(name) == "germanium" ? "G4_Ge" : "G4_Al";
        if (material->GetName() != expected) throw std::runtime_error("Canonical material changed");
        output << material->GetName() << ',' << energy << ',' << material->GetDensity()/(g/cm3);
        for (const auto* process : {"phot", "compt", "Rayl", "conv"}) {
          const double rate = calculator.GetCrossSectionPerVolume(energy*keV,G4Gamma::Gamma(),process,
              material,volume->GetRegion())*mm;
          if (!(std::isfinite(rate) && rate >= 0.)) throw std::runtime_error("Invalid initialized passive rate");
          output << ',' << rate;
        }
        output << '\n';
      }
    }
    if (!energies.eof() || !output) throw std::runtime_error("Malformed energy input or rate output");
    std::cout << "GEANT4_VERSION=" << G4Version << '\n';
  }
};
}

int main(int argc,char** argv) {
  try {
    PassiveRates rates;
    G4GenericMessenger messenger(&rates,"/GeSignal/PassiveRates/","Initialized passive interaction rates");
    messenger.DeclareMethod("Save",&PassiveRates::Save).SetStates(G4State_Idle);
    RMGDefaultCli app;
    app.ParseCliArgs(argc,argv);
    app.SetupLoggingAndIpc();
    return app.RunSimulation(argc,argv);
  } catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
