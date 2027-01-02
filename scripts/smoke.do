onerror {quit -code 1}
vcd file smoke.vcd
vcd add /tb_signed_smoke/clk /tb_signed_smoke/rst_n /tb_signed_smoke/sample_in
vcd add /tb_signed_smoke/dut/extended /tb_signed_smoke/dut/shifted
run -all
vcd flush
quit -f
