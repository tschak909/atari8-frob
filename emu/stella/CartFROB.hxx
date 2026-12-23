//============================================================================
// CartFROB: the atari8-frob board as a Stella cartridge, for the rig.
// The image, breakpoints and mailboxes live in shared memory with the
// atari800 side (emu/frobshm.c); the 2600 half of the frob core
// (atari8-frob core/frob.c) answers every cart access, as the RP does.
// Stella's ROM file is ignored. Enabled by setting $FROB_SHM.
//============================================================================
#ifndef CARTRIDGE_FROB_HXX
#define CARTRIDGE_FROB_HXX

class System;

#include "bspf.hxx"
#include "Cart.hxx"

extern "C" {
#include "frob/frob.h"
}

class CartridgeFROB : public Cartridge
{
  public:
    CartridgeFROB(ByteSpan image, string_view md5, const Settings& settings);
    ~CartridgeFROB() override;

    void reset() override;
    void install(System& system) override;
    uInt8 peek(uInt16 address) override;
    uInt8 peekOob(uInt16 address) override;
    bool poke(uInt16 address, uInt8 value) override;
    bool pokeOob(uInt16, uInt8) override { return false; }
    bool patch(uInt16 address, uInt8 value) override;
    ByteSpan getImage() const override;
    string name() const override { return "CartridgeFROB"; }
    bool save(Serializer&) const override { return true; }
    bool load(Serializer&) override { return true; }

  private:
    uInt8 access(uInt16 address, bool write, uInt8 value);

    frob_shared_t* mySh{nullptr};
    frob_vcs_t myVcs{};
    uInt16 myLastOff{0xFFFF};
    uInt64 myLastCycle{0};
    uInt8 myLastByte{0};
    uInt8 myPending{0};
    bool myHavePending{false};
    uInt32 myLag{1};             // FROB_LAG: requests every N accesses
    uInt32 myLagCount{0};
    uInt8 myDummy[4096]{};

    CartridgeFROB() = delete;
    CartridgeFROB(const CartridgeFROB&) = delete;
    CartridgeFROB& operator=(const CartridgeFROB&) = delete;
};

#endif
